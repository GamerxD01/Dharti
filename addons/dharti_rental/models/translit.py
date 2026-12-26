"""Hindi names in Latin letters, so an English screen never shows Devanagari names.

Simple, predictable rules for names (not a full transliteration scheme): रमेश पटेल → Ramesh Patel,
सुनीता वर्मा → Sunita Varma, कमला → Kamla, गुलावट → Gulavat. The original stays in a Hindi field.
"""
import re

CONS = {
    'क': 'k', 'ख': 'kh', 'ग': 'g', 'घ': 'gh', 'ङ': 'n', 'च': 'ch', 'छ': 'chh', 'ज': 'j', 'झ': 'jh', 'ञ': 'n',
    'ट': 't', 'ठ': 'th', 'ड': 'd', 'ढ': 'dh', 'ण': 'n', 'त': 't', 'थ': 'th', 'द': 'd', 'ध': 'dh', 'न': 'n',
    'प': 'p', 'फ': 'ph', 'ब': 'b', 'भ': 'bh', 'म': 'm', 'य': 'y', 'र': 'r', 'ल': 'l', 'व': 'v', 'श': 'sh',
    'ष': 'sh', 'स': 's', 'ह': 'h', 'ळ': 'l',
}
NUKTA = {'क': 'q', 'ख': 'kh', 'ग': 'gh', 'ज': 'z', 'ड': 'r', 'ढ': 'rh', 'फ': 'f', 'य': 'y'}
PRECOMPOSED = {'क़': 'क\u093c', 'ख़': 'ख\u093c', 'ग़': 'ग\u093c', 'ज़': 'ज\u093c', 'ड़': 'ड\u093c', 'ढ़': 'ढ\u093c',
               'फ़': 'फ\u093c', 'य़': 'य\u093c'}
VOWELS = {'अ': 'a', 'आ': 'a', 'इ': 'i', 'ई': 'i', 'उ': 'u', 'ऊ': 'u', 'ऋ': 'ri', 'ए': 'e', 'ऐ': 'ai',
          'ओ': 'o', 'औ': 'au', 'ऑ': 'o'}
MATRAS = {'\u093e': 'a', '\u093f': 'i', '\u0940': 'i', '\u0941': 'u', '\u0942': 'u', '\u0943': 'ri',
          '\u0947': 'e', '\u0948': 'ai', '\u094b': 'o', '\u094c': 'au', '\u0949': 'o'}
VIRAMA, NUKTA_SIGN = '\u094d', '\u093c'
NASAL = {'\u0902': 'n', '\u0901': 'n'}
DEV = re.compile(r'[\u0900-\u097f]')
WHOLE = {'सिंह': 'Singh', 'सिंग': 'Singh', 'जी': 'Ji'}


def _word(w):
    for k, v in PRECOMPOSED.items():
        w = w.replace(k, v)
    # syllables: (consonant or vowel, vowel sound or None for inherent a, 'x' for none)
    units, i = [], 0
    while i < len(w):
        c = w[i]
        if c in CONS:
            sound = CONS[c]
            if i + 1 < len(w) and w[i + 1] == NUKTA_SIGN:
                sound = NUKTA.get(c, sound)
                i += 1
            vowel = None
            if i + 1 < len(w) and w[i + 1] in MATRAS:
                vowel = MATRAS[w[i + 1]]
                i += 1
            elif i + 1 < len(w) and w[i + 1] == VIRAMA:
                vowel = 'x'
                i += 1
            units.append([sound, vowel, ''])
        elif c in VOWELS:
            units.append(['', VOWELS[c], ''])
        elif c in NASAL and units:
            units[-1][2] += NASAL[c]
        elif c == '\u0903' and units:
            units[-1][2] += 'h'
        elif not DEV.match(c):
            units.append([c, 'x', ''])
        i += 1
    n = len(units)
    out = []
    for k, (cons, vowel, tail) in enumerate(units):
        if vowel is None:  # inherent a, dropped at the end of a word unless it ends in a cluster (महेंद्र)
            after_cluster = k > 0 and units[k - 1][1] == 'x'
            vowel = '' if (k == n - 1 and n > 1 and not after_cluster) else 'a'
        elif vowel == 'x':
            vowel = ''
        if tail == 'n' and k + 1 < n and units[k + 1][0][:1] in ('b', 'p', 'm'):
            tail = 'm'
        out.append(cons + vowel + tail)
    return ''.join(out)


def to_latin(text):
    """Latin spelling for a Devanagari name; text with no Devanagari comes back unchanged."""
    if not text or not DEV.search(text):
        return text
    words = re.split(r'(\s+)', text.strip())
    return ''.join(WHOLE.get(w) or (_word(w).capitalize() if DEV.search(w) else w) for w in words)
