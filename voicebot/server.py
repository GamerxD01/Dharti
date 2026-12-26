"""Dharti voice line: Exotel's Voicebot applet streams the caller's voice here.

We play a beep, record until the farmer stops talking (or presses #), hang up the
stream so the Exotel flow moves on, then post the recording to Odoo, which
transcribes it with Sarvam and turns it into a draft booking.
"""
import asyncio
import base64
import io
import json
import logging
import math
import os
import struct
import time
import wave

from aiohttp import ClientSession, ClientTimeout, web

ODOO = os.environ.get('ODOO_URL', 'http://odoo:8069').rstrip('/')
RATE = 8000                 # Exotel default: 16-bit mono PCM, 20 ms frames
FRAME_MS = 20
MAX_SECONDS = 45            # hard stop for one request
NO_SPEECH_SECONDS = 10      # caller said nothing
SILENCE_END_MS = 1800       # pause that ends the request
MIN_RMS = 450

log = logging.getLogger('dharti.voicebot')


def beep(ms=400, hz=800):
    n = RATE * ms // 1000
    return b''.join(struct.pack('<h', int(9000 * math.sin(2 * math.pi * hz * i / RATE))) for i in range(n))


BEEP = beep()


def rms(pcm):
    count = len(pcm) // 2
    if not count:
        return 0
    samples = struct.unpack(f'<{count}h', pcm[:count * 2])
    return math.sqrt(sum(s * s for s in samples) / count)


def to_wav(pcm):
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return buf.getvalue()


async def send_audio(ws, sid, pcm):
    chunk = RATE * 2 // 10  # 100 ms = 1600 bytes, a multiple of the 320-byte frame
    for i in range(0, len(pcm), chunk):
        part = pcm[i:i + chunk]
        part += b'\0' * (-len(part) % 320)
        await ws.send_str(json.dumps({'event': 'media', 'stream_sid': sid,
                                      'media': {'payload': base64.b64encode(part).decode()}}))


async def post_to_odoo(token, caller, call_sid, pcm):
    params = {'token': token, 'from': caller, 'sid': call_sid}
    async with ClientSession(timeout=ClientTimeout(total=150)) as s:
        async with s.post(f'{ODOO}/dharti/hook/voicebot/audio', params=params, data=to_wav(pcm),
                          headers={'Content-Type': 'audio/wav'}) as r:
            log.info('call %s: Odoo answered %s', call_sid, r.status)


def wav_to_pcm(data):
    """8 kHz mono 16-bit PCM out of a WAV (Sarvam sends 8 kHz when asked)."""
    with wave.open(io.BytesIO(data), 'rb') as w:
        if w.getframerate() != RATE or w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise ValueError(f"need 8 kHz mono 16-bit, got {w.getframerate()} Hz x{w.getnchannels()}")
        return w.readframes(w.getnframes())


async def confirm(ws, token, sid, call_sid, custom):
    """Confirmation call: fetch this call's Hindi message from Odoo, play it twice, then hang up."""
    params = {'token': token, 'call_sid': call_sid or '', 'custom': custom or ''}
    async with ClientSession(timeout=ClientTimeout(total=30)) as s:
        async with s.get(f'{ODOO}/dharti/hook/voicebot/confirm-audio', params=params) as r:
            if r.status != 200:
                log.warning('call %s: no confirmation audio (%s)', call_sid, r.status)
                return
            pcm = wav_to_pcm(await r.read())
    silence = b'\0' * (RATE * 2)  # one second
    await send_audio(ws, sid, silence[: RATE] + pcm + silence + pcm + silence[: RATE])
    # media is sent faster than it plays: wait for it to finish before closing the stream
    await asyncio.sleep((len(pcm) * 2 + RATE * 3) / (RATE * 2) + 0.5)


async def media(request):
    token = request.query.get('token', '')
    mode = request.query.get('mode', 'listen')
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    sid = caller = call_sid = None
    pcm, speech, quiet_ms, noise = bytearray(), False, 0, None
    started = time.monotonic()
    async for msg in ws:
        if msg.type != web.WSMsgType.TEXT:
            continue
        data = json.loads(msg.data)
        event = data.get('event')
        if event == 'start':
            st = data.get('start') or {}
            sid = data.get('stream_sid') or st.get('stream_sid')
            caller, call_sid = st.get('from'), st.get('call_sid')
            cp = st.get('custom_parameters') or {}
            token = token or cp.get('token', '')
            if (cp.get('mode') or mode) == 'confirm':
                try:
                    await confirm(ws, token, sid, call_sid, cp.get('CustomField') or cp.get('custom_field'))
                except Exception:
                    log.exception('confirmation call %s failed', call_sid)
                await ws.close()
                return ws
            await send_audio(ws, sid, BEEP)
            started = time.monotonic()
        elif event == 'media':
            frame = base64.b64decode((data.get('media') or {}).get('payload') or b'')
            if time.monotonic() - started < 0.5:  # skip our own beep echo
                continue
            level = rms(frame)
            if noise is None:
                noise = level
            threshold = max(MIN_RMS, noise * 3)
            if level > threshold:
                speech, quiet_ms = True, 0
            else:
                noise = noise * 0.95 + level * 0.05
                quiet_ms += FRAME_MS
            if speech:
                pcm += frame
            elapsed = time.monotonic() - started
            if (speech and quiet_ms >= SILENCE_END_MS) or elapsed > MAX_SECONDS or \
                    (not speech and elapsed > NO_SPEECH_SECONDS):
                break
        elif event == 'dtmf' and (data.get('dtmf') or {}).get('digit') == '#':
            break
        elif event == 'stop':
            break
    await ws.close()  # Exotel moves to the next applet (thank-you message)
    if caller and token:
        if len(pcm) > RATE * 2 // 2:  # at least half a second of speech
            asyncio.create_task(post_to_odoo(token, caller, call_sid, bytes(pcm)))
        else:
            asyncio.create_task(post_to_odoo(token, caller, call_sid, b''))
    return ws


async def health(_request):
    return web.Response(text='ok')


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(message)s')
    app = web.Application()
    app.router.add_get('/media', media)
    app.router.add_get('/', health)
    web.run_app(app, port=int(os.environ.get('PORT', 8765)))


if __name__ == '__main__':
    main()
