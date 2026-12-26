/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";
import { Component, onWillStart, useState, xml } from "@odoo/owl";

// Words on these two pages. Odoo's own screens get Hindi from the language pack and i18n/hi.po.
const WORDS = {
    en: {
        hello: "Today", waiting: "Waiting for a date", jobs: "Jobs today", owed: "Farmers owe",
        from_n: (n) => `from ${n} farmer${n === 1 ? "" : "s"}`,
        todo: "To do", nothing: "Nothing to do right now. New requests will show here.",
        next_title: "Next in line", next_line: (d) => d === 0 ? "asked today" : `waiting ${d} day${d === 1 ? "" : "s"}`,
        acres: "acres", needed: "needed from", give_date: "Give a date", hand_over: "Hand over the tool", operator: "Operator", any_operator: "Any free operator", open: "Open", all: "See all",
        more_waiting: (n) => `${n} more waiting`,
        msgs_title: "Messages a person must read", call: "Call", done: "Done",
        said: "Said", heard_nothing: "Could not hear the message",
        bill_title: "Finished jobs to bill", bill_line: (n) => `${n} job${n === 1 ? "" : "s"} finished, no bill yet`,
        make_bills: "Make the bills",
        down_title: "Broken machines", fixed: "It is fixed",
        service_title: "Service due", over: (h) => `${h} hours past service`, serviced: "Serviced",
        late_title: "Tools not returned", late: (d) => `${d} day${d === 1 ? "" : "s"} late`,
        emi_title: "Loan payments this week", emi_in: (d) => d === 0 ? "today" : `in ${d} day${d === 1 ? "" : "s"}`,
        today_jobs: "Today's jobs", no_jobs: "No jobs today.",
        owe_title: "Owe the most", owe_since: (d) => `unpaid since ${d}`, call_dues: "Dharti calls them",
        profit: "Profit, last 10 weeks", profit_sub: (b) => `after pay, diesel, parts · billed ${b}`,
        accepted: "Operator accepted", not_accepted: "Not accepted yet",
        money_title: "Money, last 10 weeks", billed: "Billed", got: "Collected", profit_title: "What each machine leaves after costs",
        profit_note: "Earned minus operator pay, diesel and parts", op_title: "Work brought in by each operator",
        jobs_n: (n) => `${n} jobs`, hrs: "h", left: "left", all_reports: "Open earnings report",
        st: { scheduled: "Booked", in_progress: "Working", done: "Finished", billed: "Billed" },
        scheduled_ok: "Date given. The farmer has been told.", bills_ok: (n) => `${n} bill${n === 1 ? "" : "s"} made.`,
        saved: "Saved.",
        machines: "Machines and tools", tab_all: "All", tab_ready: "Ready", tab_out: "With farmers",
        tab_down: "Broken", ready: "Ready", working: "In a field", with: "With", until: "till",
        broken: "Broken", in_service: "At service", due: "Service due", hours: "hours run",
        to_service: (h) => `service in ${h} h`, broke: "Broke down", none: "Nothing here.",
        noname_title: "Farmers without a name", noname_line: "Booked by phone or SMS without saying a name. Call and ask.",
        noname_ph: "Farmer's name", save: "Save",
        records: "Full records / add a machine", op_label: "Operator:", till: (t) => `till ${t}`, kind: "Kind", all_kinds: "All kinds", find: "Find",
        find_ph: "Machine name, farmer or village", more_msgs: (n) => `${n} more messages`,
        ch: { whatsapp: "WhatsApp", sms: "SMS", voice: "Phone call", missed_call: "Missed call" },
    },
    hi: {
        hello: "आज", waiting: "तारीख का इंतज़ार", jobs: "आज के काम", owed: "किसानों पर बाकी",
        from_n: (n) => n === 1 ? "1 किसान से" : `${n} किसानों से`,
        todo: "करने के काम", nothing: "अभी कोई काम नहीं है। नई माँग यहाँ दिखेगी।",
        next_title: "अगला नंबर", next_line: (d) => d === 0 ? "आज माँगा" : `${d} दिन से इंतज़ार`,
        acres: "एकड़", needed: "चाहिए", give_date: "तारीख दें", hand_over: "औज़ार दें", operator: "ड्राइवर", any_operator: "कोई भी खाली ड्राइवर", open: "खोलें", all: "सब देखें",
        more_waiting: (n) => `${n} और इंतज़ार में`,
        msgs_title: "संदेश जो किसी को पढ़ने हैं", call: "फ़ोन करें", done: "हो गया",
        said: "कहा", heard_nothing: "संदेश सुनाई नहीं दिया",
        bill_title: "पूरे काम, बिल बाकी", bill_line: (n) => `${n} काम पूरे, बिल नहीं बना`,
        make_bills: "बिल बनाएँ",
        down_title: "खराब मशीनें", fixed: "ठीक हो गई",
        service_title: "सर्विस का समय", over: (h) => `सर्विस से ${h} घंटे ऊपर`, serviced: "सर्विस हो गई",
        late_title: "औज़ार वापस नहीं आए", late: (d) => `${d} दिन देर`,
        emi_title: "इस हफ़्ते की किस्तें", emi_in: (d) => d === 0 ? "आज" : `${d} दिन में`,
        today_jobs: "आज के काम", no_jobs: "आज कोई काम नहीं।",
        owe_title: "सबसे ज़्यादा बाकी", owe_since: (d) => `${d} से बाकी`, call_dues: "धरती से कॉल कराएँ",
        profit: "मुनाफ़ा, पिछले 10 हफ़्ते", profit_sub: (b) => `मज़दूरी, डीज़ल, पुर्ज़े घटाकर · बिल ${b}`,
        accepted: "ड्राइवर ने माना", not_accepted: "अभी माना नहीं",
        money_title: "पैसा, पिछले 10 हफ़्ते", billed: "बिल बने", got: "पैसा मिला", profit_title: "हर मशीन से ख़र्च के बाद कितना बचा",
        profit_note: "कमाई में से ड्राइवर का पैसा, डीज़ल और पुर्ज़े घटाकर", op_title: "हर ड्राइवर ने कितना काम किया",
        jobs_n: (n) => `${n} काम`, hrs: "घं", left: "बचा", all_reports: "पूरी कमाई रिपोर्ट",
        st: { scheduled: "बुक", in_progress: "चल रहा", done: "पूरा", billed: "बिल बना" },
        scheduled_ok: "तारीख दे दी। किसान को बता दिया।", bills_ok: (n) => `${n} बिल बने।`,
        saved: "हो गया।",
        machines: "मशीनें और औज़ार", tab_all: "सब", tab_ready: "तैयार", tab_out: "किसान के पास",
        tab_down: "खराब", ready: "तैयार", working: "खेत में", with: "किसके पास", until: "तक",
        broken: "खराब", in_service: "सर्विस में", due: "सर्विस बाकी", hours: "घंटे चली",
        to_service: (h) => `${h} घंटे में सर्विस`, broke: "खराब हुई", none: "यहाँ कुछ नहीं।",
        noname_title: "बिना नाम के किसान", noname_line: "फ़ोन या SMS से बुक किया, नाम नहीं बताया। फ़ोन करके पूछें।",
        noname_ph: "किसान का नाम", save: "सेव करें",
        records: "पूरी जानकारी / नई मशीन", op_label: "ड्राइवर:", till: (t) => `${t} तक`, kind: "किस्म", all_kinds: "सभी किस्में", find: "खोजें",
        find_ph: "मशीन का नाम, किसान या गाँव", more_msgs: (n) => `${n} और संदेश`,
        ch: { whatsapp: "WhatsApp", sms: "SMS", voice: "फ़ोन कॉल", missed_call: "मिस्ड कॉल" },
    },
};

const inr = (n) => "₹" + Math.round(n || 0).toLocaleString("en-IN");
// Server methods return window actions without a views list; the web client needs one.
const withViews = (a) => (a.type === "ir.actions.act_window" && !a.views
    ? { ...a, views: (a.view_mode || "form").split(",").map((v) => [false, v === "tree" ? "list" : v]) } : a);
const langOf = () => ((user.lang || "en_US").startsWith("hi") ? "hi" : "en");

export async function switchLanguage(orm, code) {
    await orm.call("dharti.board", "set_language", [code]);
    window.location.reload();
}

class LangSwitch extends Component {
    static props = { compact: { type: Boolean, optional: true } };
    static template = xml`
<div class="dh-lang" role="group" aria-label="Language / भाषा">
  <button t-att-class="lang === 'en' ? 'on' : ''" t-att-aria-pressed="lang === 'en' ? 'true' : 'false'"
          t-att-disabled="busy.on" t-on-click="() => this.pick('en')">English</button>
  <button t-att-class="lang === 'hi' ? 'on' : ''" t-att-aria-pressed="lang === 'hi' ? 'true' : 'false'"
          t-att-disabled="busy.on" t-on-click="() => this.pick('hi')" lang="hi">हिंदी</button>
</div>`;
    setup() {
        this.orm = useService("orm");
        this.lang = langOf();
        this.busy = useState({ on: false });
    }
    async pick(code) {
        if (code === this.lang || this.busy.on) return;
        this.busy.on = true;
        await switchLanguage(this.orm, code);
    }
}

class OwnerHome extends Component {
    static props = ["*"];
    static template = xml`
<div class="o_dharti o_dharti_home" t-att-lang="lang">
  <header class="dh-head">
    <div>
      <div class="dh-eyebrow">Dharti Agri Rentals</div>
      <h1><t t-esc="w.hello"/> <span class="dh-date" t-esc="dateText"/></h1>
    </div>
  </header>

  <t t-if="state.d">
    <t t-set="d" t-value="state.d"/>
    <div class="dh-figures dh-figures-4">
      <button class="dh-fig" t-on-click="() => this.open('dharti_rental.action_booking_queue')">
        <span t-esc="w.waiting"/><strong class="dh-num" t-esc="d.queue_count"/>
      </button>
      <button class="dh-fig" t-on-click="() => this.open('dharti_rental.action_dispatch_board')">
        <span t-esc="w.jobs"/><strong class="dh-num" t-esc="d.jobs_today"/>
      </button>
      <button class="dh-fig owed" t-on-click="() => this.open('dharti_rental.action_farmer_bills')">
        <span t-esc="w.owed"/><strong class="dh-num" t-esc="inr(d.owed)"/>
        <small t-if="d.owed_farmers" t-esc="w.from_n(d.owed_farmers)"/>
      </button>
      <button class="dh-fig profit" t-on-click="() => this.open('dharti_rental.action_owner_board')">
        <span t-esc="w.profit"/><strong class="dh-num" t-esc="inr(d.charts.total_profit)"/>
        <small t-esc="w.profit_sub(inr(d.charts.total_billed))"/>
      </button>
    </div>

    <t t-set="c" t-value="d.charts"/>
    <section class="dh-charts" t-if="c and c.total_billed">
      <div class="dh-card dh-chart dh-chart-wide">
        <div class="dh-chart-head">
          <h3 t-esc="w.money_title"/>
          <div class="dh-legend">
            <span><i class="k-billed"/><t t-esc="w.billed"/> <b class="dh-num" t-esc="inr(c.total_billed)"/></span>
            <span><i class="k-got"/><t t-esc="w.got"/> <b class="dh-num" t-esc="inr(c.total_got)"/></span>
          </div>
        </div>
        <div class="dh-weeks" role="img" t-att-aria-label="w.money_title">
          <div class="dh-week" t-foreach="c.weeks" t-as="wk" t-key="wk.start"
               t-att-title="day(wk.start) + ': ' + w.billed + ' ' + inr(wk.billed) + ', ' + w.got + ' ' + inr(wk.got)">
            <div class="dh-week-bars">
              <div class="b-billed" t-att-style="'height:' + pct(wk.billed, weekMax) + '%'"/>
              <div class="b-got" t-att-style="'height:' + pct(wk.got, weekMax) + '%'"/>
            </div>
            <small t-esc="day(wk.start)"/>
          </div>
        </div>
      </div>
      <div class="dh-card dh-chart">
        <div class="dh-chart-head"><h3 t-esc="w.profit_title"/></div>
        <small class="dh-chart-note" t-esc="w.profit_note"/>
        <ul class="dh-hbars">
          <li t-foreach="c.machines" t-as="m" t-key="m.id" t-on-click="() => this.openRec('maintenance.equipment', m.id)">
            <span class="dh-hb-name" t-esc="m.name"/>
            <span class="dh-hb-track"><span t-att-class="'dh-hb-fill' + (m.profit &lt; 0 ? ' neg' : '')" t-att-style="'width:' + pct(Math.abs(m.profit), profitMax) + '%'"/></span>
            <span class="dh-hb-val dh-num" t-esc="inr(m.profit)"/>
          </li>
        </ul>
      </div>
      <div class="dh-card dh-chart" t-if="c.operators.length">
        <div class="dh-chart-head"><h3 t-esc="w.op_title"/></div>
        <ul class="dh-hbars">
          <li t-foreach="c.operators" t-as="o" t-key="o.id" t-on-click="() => this.openRec('hr.employee', o.id)">
            <span class="dh-hb-name"><t t-esc="o.name"/><small t-esc="w.jobs_n(o.jobs) + ' · ' + o.hours + ' ' + w.hrs"/></span>
            <span class="dh-hb-track"><span class="dh-hb-fill op" t-att-style="'width:' + pct(o.revenue, opMax) + '%'"/></span>
            <span class="dh-hb-val dh-num" t-esc="inr(o.revenue)"/>
          </li>
        </ul>
        <button class="dh-btn ghost dh-chart-more" t-on-click="() => this.open('dharti_rental.action_owner_board')" t-esc="w.all_reports"/>
      </div>
    </section>

    <h2 class="dh-section" t-esc="w.todo"/>
    <ol class="dh-todo" t-if="hasWork">
      <li t-if="d.next">
        <div class="dh-todo-k" t-esc="w.next_title"/>
        <div class="dh-todo-body">
          <div class="dh-todo-main">
            <strong t-esc="d.next.farmer"/><t t-if="d.next.village">, <t t-esc="d.next.village"/></t>
            <span class="dh-dot">·</span><t t-esc="d.next.service"/>
            <t t-if="d.next.acres"><span class="dh-dot">·</span><span class="dh-num" t-esc="d.next.acres"/> <t t-esc="w.acres"/></t>
          </div>
          <small>
            <t t-esc="d.next.ref"/> · <t t-esc="w.next_line(d.next.waiting_days)"/>
            <t t-if="d.next.needed"> · <t t-esc="w.needed"/> <t t-esc="day(d.next.needed)"/></t>
            <t t-if="d.queue_count > 1"> · <a href="#" t-on-click.prevent="() => this.open('dharti_rental.action_booking_queue')" t-esc="w.more_waiting(d.queue_count - 1)"/></t>
          </small>
        </div>
        <div class="dh-todo-act">
          <label class="dh-pick" t-if="d.next.operators.length">
            <span t-esc="w.operator"/>
            <select t-on-change="(ev) => this.pickOperator(d.next.id, ev.target.value)">
              <option value="0" t-att-selected="!d.next.pref" t-esc="w.any_operator"/>
              <t t-foreach="d.next.operators" t-as="o" t-key="o.id">
                <option t-att-value="o.id" t-att-selected="o.id === d.next.pref" t-esc="o.name"/>
              </t>
            </select>
          </label>
          <button class="dh-btn" t-if="d.next.tool" t-att-disabled="state.busy"
                  t-on-click="() => this.run('dharti.booking', 'action_hand_over_tool', [d.next.id])" t-esc="w.hand_over"/>
          <button class="dh-btn" t-else="" t-att-disabled="state.busy" t-on-click="() => this.schedule(d.next.id)" t-esc="w.give_date"/>
          <button class="dh-btn ghost" t-on-click="() => this.openRec('dharti.booking', d.next.id)" t-esc="w.open"/>
        </div>
      </li>

      <t t-foreach="d.messages" t-as="m" t-key="m.id">
        <li>
          <div class="dh-todo-k" t-if="m_first" t-esc="w.msgs_title"/>
          <div class="dh-todo-k" t-else=""/>
          <div class="dh-todo-body">
            <div class="dh-todo-main"><strong t-esc="m.who or m.phone"/>
              <span class="dh-tag" t-esc="w.ch[m.channel] or m.channel"/></div>
            <small>
              <t t-if="m.said">“<t t-esc="m.said"/>”</t><t t-else="" t-esc="w.heard_nothing"/>
            </small>
            <small class="warn" t-if="m.note" t-esc="m.note"/>
            <small t-if="m_last and d.messages_count > d.messages.length">
              <a href="#" t-on-click.prevent="() => this.open('dharti_rental.action_inbox')" t-esc="w.more_msgs(d.messages_count - d.messages.length)"/>
            </small>
          </div>
          <div class="dh-todo-act">
            <a class="dh-btn" t-if="m.phone" t-att-href="'tel:+91' + m.phone" t-esc="w.call"/>
            <button class="dh-btn ghost" t-on-click="() => this.run('dharti.message', 'action_mark_done', [m.id])" t-esc="w.done"/>
            <button class="dh-btn ghost" t-on-click="() => this.openRec('dharti.message', m.id)" t-esc="w.open"/>
          </div>
        </li>
      </t>

      <li t-if="d.to_bill.length">
        <div class="dh-todo-k" t-esc="w.bill_title"/>
        <div class="dh-todo-body"><div class="dh-todo-main" t-esc="w.bill_line(d.to_bill.length)"/></div>
        <div class="dh-todo-act">
          <button class="dh-btn" t-att-disabled="state.busy" t-on-click="makeBills" t-esc="w.make_bills"/>
        </div>
      </li>

      <t t-foreach="d.no_name" t-as="f" t-key="'nn' + f.id">
        <li>
          <div class="dh-todo-k" t-if="f_first" t-esc="w.noname_title"/>
          <div class="dh-todo-k" t-else=""/>
          <div class="dh-todo-body">
            <div class="dh-todo-main"><strong class="dh-num" t-esc="f.phone"/><t t-if="f.village">, <t t-esc="f.village"/></t></div>
            <small t-esc="w.noname_line"/>
          </div>
          <form class="dh-todo-act" t-on-submit.prevent="(ev) => this.saveName(f.id, ev)">
            <a class="dh-btn ghost" t-if="f.phone" t-att-href="'tel:+91' + f.phone" t-esc="w.call"/>
            <input class="dh-input" name="n" required="1" minlength="2" t-att-placeholder="w.noname_ph" t-att-aria-label="w.noname_ph"/>
            <button class="dh-btn" type="submit" t-esc="w.save"/>
          </form>
        </li>
      </t>

      <t t-foreach="d.down" t-as="m" t-key="'down' + m.id">
        <li>
          <div class="dh-todo-k bad" t-if="m_first" t-esc="w.down_title"/>
          <div class="dh-todo-k" t-else=""/>
          <div class="dh-todo-body"><div class="dh-todo-main"><strong t-esc="m.name"/></div></div>
          <div class="dh-todo-act">
            <button class="dh-btn" t-on-click="() => this.run('maintenance.equipment', 'action_dharti_back_in_service', [m.id])" t-esc="w.fixed"/>
          </div>
        </li>
      </t>

      <t t-foreach="d.service_due" t-as="m" t-key="'svc' + m.id">
        <li>
          <div class="dh-todo-k warn" t-if="m_first" t-esc="w.service_title"/>
          <div class="dh-todo-k" t-else=""/>
          <div class="dh-todo-body"><div class="dh-todo-main"><strong t-esc="m.name"/></div>
            <small t-if="m.over > 0" t-esc="w.over(m.over)"/></div>
          <div class="dh-todo-act">
            <button class="dh-btn" t-on-click="() => this.run('maintenance.equipment', 'action_dharti_serviced', [m.id])" t-esc="w.serviced"/>
          </div>
        </li>
      </t>

      <t t-foreach="d.late_tools" t-as="l" t-key="'late' + l.id">
        <li>
          <div class="dh-todo-k bad" t-if="l_first" t-esc="w.late_title"/>
          <div class="dh-todo-k" t-else=""/>
          <div class="dh-todo-body"><div class="dh-todo-main"><strong t-esc="l.tool"/><span class="dh-dot">·</span><t t-esc="l.farmer"/></div>
            <small class="bad" t-esc="w.late(l.days)"/></div>
          <div class="dh-todo-act">
            <a class="dh-btn" t-if="l.phone" t-att-href="'tel:+91' + l.phone" t-esc="w.call"/>
            <button class="dh-btn ghost" t-on-click="() => this.openRec('dharti.tool.loan', l.id)" t-esc="w.open"/>
          </div>
        </li>
      </t>

      <t t-foreach="d.owers" t-as="o" t-key="'owe' + o.id">
        <li>
          <div class="dh-todo-k warn" t-if="o_first" t-esc="w.owe_title"/>
          <div class="dh-todo-k" t-else=""/>
          <div class="dh-todo-body"><div class="dh-todo-main"><strong t-esc="o.name"/><t t-if="o.village">, <t t-esc="o.village"/></t>
            <span class="dh-dot">·</span><span class="dh-num" t-esc="inr(o.due)"/></div>
            <small t-if="o.since" t-esc="w.owe_since(day(o.since))"/></div>
          <div class="dh-todo-act">
            <button class="dh-btn" t-on-click="() => this.run('res.partner', 'action_dharti_call_dues', [o.id])" t-esc="w.call_dues"/>
            <a class="dh-btn ghost" t-if="o.phone" t-att-href="'tel:+91' + o.phone" t-esc="w.call"/>
          </div>
        </li>
      </t>

      <t t-foreach="d.emis" t-as="e" t-key="'emi' + e.id">
        <li>
          <div class="dh-todo-k" t-if="e_first" t-esc="w.emi_title"/>
          <div class="dh-todo-k" t-else=""/>
          <div class="dh-todo-body"><div class="dh-todo-main"><strong t-esc="e.name"/><span class="dh-dot">·</span><span class="dh-num" t-esc="inr(e.amount)"/></div>
            <small t-esc="w.emi_in(e.days)"/></div>
          <div class="dh-todo-act"/>
        </li>
      </t>
    </ol>
    <p class="dh-empty dh-card" t-else="" t-esc="w.nothing"/>

    <h2 class="dh-section" t-esc="w.today_jobs"/>
    <div class="dh-card">
      <table class="dh-jobs" t-if="d.jobs.length">
        <tbody>
          <tr t-foreach="d.jobs" t-as="j" t-key="j.id" t-on-click="() => this.openRec('dharti.booking', j.id)">
            <td class="dh-num" t-esc="j.time"/>
            <td><strong t-esc="j.farmer"/><small t-esc="j.village"/></td>
            <td><t t-esc="j.service"/><small t-esc="j.machines"/></td>
            <td><t t-esc="j.operator"/></td>
            <td><span t-att-class="'dh-state s-' + j.state" t-esc="w.st[j.state] or j.state"/>
              <small t-if="j.state === 'scheduled'" t-att-class="j.accepted ? 'dh-acc yes' : 'dh-acc'" t-esc="j.accepted ? w.accepted : w.not_accepted"/></td>
          </tr>
        </tbody>
      </table>
      <p class="dh-empty" t-else="" t-esc="w.no_jobs"/>
    </div>
  </t>
</div>`;

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.inr = inr;
        this.lang = langOf();
        this.w = WORDS[this.lang];
        this.state = useState({ d: null, busy: false });
        const today = new Date();
        this.dateText = today.toLocaleDateString(this.lang === "hi" ? "hi-IN" : "en-IN",
            { weekday: "long", day: "numeric", month: "long" });
        onWillStart(() => this.load());
    }

    day(iso) {
        return new Date(iso + "T00:00:00").toLocaleDateString(this.lang === "hi" ? "hi-IN" : "en-IN", { day: "numeric", month: "short" });
    }

    pct(v, max) {
        return max > 0 ? Math.max(Math.round((v / max) * 100), v ? 2 : 0) : 0;
    }

    get weekMax() {
        return Math.max(0, ...this.state.d.charts.weeks.map((w) => w.billed));
    }

    get profitMax() {
        return Math.max(0, ...this.state.d.charts.machines.map((m) => Math.abs(m.profit)));
    }

    get opMax() {
        return Math.max(0, ...this.state.d.charts.operators.map((o) => o.revenue));
    }

    get hasWork() {
        const d = this.state.d;
        return d.next || d.messages.length || d.no_name.length || d.to_bill.length || d.down.length || d.service_due.length
            || d.late_tools.length || d.emis.length || (d.owers || []).length;
    }

    async load() {
        this.state.d = await this.orm.call("dharti.board", "owner_home", []);
    }

    async run(model, method, ids, okText) {
        this.state.busy = true;
        try {
            const res = await this.orm.call(model, method, [ids]);
            if (res && typeof res === "object" && res.type) {
                await this.action.doAction(withViews(res), { onClose: () => this.load() });
            } else {
                this.notification.add(okText || this.w.saved, { type: "success" });
            }
        } catch (e) {
            this.notification.add(e.data?.message || e.message, { type: "danger", sticky: true });
        } finally {
            this.state.busy = false;
            await this.load();
        }
    }

    async pickOperator(bookingId, value) {
        await this.orm.write("dharti.booking", [bookingId], { operator_pref_id: Number(value) || false });
        this.state.d.next.pref = Number(value) || 0;
    }

    async saveName(id, ev) {
        const name = ev.target.n.value.trim();
        if (name.length < 2) return;
        await this.orm.write("res.partner", [id], { name });
        this.notification.add(this.w.saved, { type: "success" });
        await this.load();
    }

    schedule(id) {
        return this.run("dharti.booking", "action_schedule", [id], this.w.scheduled_ok);
    }

    makeBills() {
        const n = this.state.d.to_bill.length;
        return this.run("dharti.booking", "action_create_invoice", this.state.d.to_bill, this.w.bills_ok(n));
    }

    open(xmlid) {
        return this.action.doAction(xmlid);
    }

    openRec(model, id) {
        return this.action.doAction({ type: "ir.actions.act_window", res_model: model, res_id: id,
            views: [[false, "form"]] }, { onClose: () => this.load() });
    }
}

class MachinesSimple extends Component {
    static props = ["*"];
    static template = xml`
<div class="o_dharti o_dharti_machines" t-att-lang="lang">
  <header class="dh-head">
    <div>
      <div class="dh-eyebrow">Dharti Agri Rentals</div>
      <h1 t-esc="w.machines"/>
    </div>
    <div class="dh-head-right">
      <button class="dh-btn ghost" t-on-click="openRecords" t-esc="w.records"/>
      <div class="dh-tabs" role="tablist">
        <t t-foreach="tabs" t-as="t" t-key="t[0]">
          <button role="tab" t-att-aria-selected="state.tab === t[0] ? 'true' : 'false'"
                  t-att-class="state.tab === t[0] ? 'on' : ''" t-on-click="() => this.state.tab = t[0]">
            <t t-esc="t[1]"/> <span class="dh-num dh-count" t-esc="count(t[0])"/>
          </button>
        </t>
      </div>
    </div>
  </header>

  <div class="dh-filters" t-if="state.rows">
    <label class="dh-field">
      <span t-esc="w.kind"/>
      <select t-model="state.kind">
        <option value="" t-esc="w.all_kinds"/>
        <t t-foreach="kinds" t-as="k" t-key="k.name">
          <option t-att-value="k.name" t-esc="k.name + ' (' + k.n + ')'"/>
        </t>
      </select>
    </label>
    <label class="dh-field dh-grow">
      <span t-esc="w.find"/>
      <input type="search" t-model="state.q" t-att-placeholder="w.find_ph"/>
    </label>
  </div>
  <t t-if="state.rows">
    <t t-set="groups" t-value="grouped()"/>
    <p class="dh-empty dh-card" t-if="!groups.length" t-esc="w.none"/>
    <section t-foreach="groups" t-as="g" t-key="g.kind" class="dh-kind">
      <h2 class="dh-section"><t t-esc="g.kind"/> <small class="dh-num" t-esc="g.rows.length"/></h2>
      <div class="dh-mgrid">
        <article t-foreach="g.rows" t-as="m" t-key="m.id" t-att-class="'dh-mcard st-' + look(m)">
          <div class="dh-mtop">
            <a href="#" class="dh-mlink" t-on-click.prevent="() => this.openRec(m.id)" t-esc="m.name"/>
            <span class="dh-pill" t-esc="label(m)"/>
          </div>
          <div class="dh-mwho" t-if="m.with">
            <t t-esc="m.with"/><t t-if="m.where">, <t t-esc="m.where"/></t>
            <small t-if="m.until" t-esc="w.till(m.until)"/>
            <small class="bad" t-if="m.late_days" t-esc="lateText(m.late_days)"/>
          </div>
          <div class="dh-mmeta" t-if="m.operator"><t t-esc="w.op_label"/> <t t-esc="m.operator"/></div>
          <div class="dh-mmeta" t-if="!m.tool and m.to_service !== null">
            <span class="dh-num" t-esc="m.hours"/> <t t-esc="w.hours"/>
            <t t-if="!m.service_due"> · <t t-esc="w.to_service(m.to_service)"/></t>
          </div>
          <div class="dh-mact">
            <a class="dh-btn ghost" t-if="m.phone" t-att-href="'tel:+91' + m.phone" t-esc="callText"/>
            <button class="dh-btn" t-if="m.status === 'down' or m.status === 'service'"
                    t-on-click="() => this.run('action_dharti_back_in_service', m.id)" t-esc="w.fixed"/>
            <button class="dh-btn" t-elif="m.service_due" t-on-click="() => this.run('action_dharti_serviced', m.id)" t-esc="w.serviced"/>
            <button class="dh-btn ghost" t-if="m.status !== 'down' and m.status !== 'service'" t-on-click="() => this.run('action_dharti_breakdown', m.id)" t-esc="w.broke"/>
          </div>
        </article>
      </div>
    </section>
  </t>
</div>`;

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.lang = langOf();
        this.w = WORDS[this.lang];
        this.callText = WORDS[this.lang].call;
        this.lateText = WORDS[this.lang].late;
        this.tabs = [["all", this.w.tab_all], ["ready", this.w.tab_ready], ["out", this.w.tab_out], ["down", this.w.tab_down]];
        this.state = useState({ rows: null, tab: "all", kind: "", q: "" });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.rows = (await this.orm.call("dharti.board", "machines_simple", [])).machines;
    }

    look(m) {
        if (m.status === "down") return "down";
        if (m.status === "service") return "service";
        if (m.with || m.status === "working" || m.status === "lent") return "out";
        if (m.service_due) return "due";
        return "ready";
    }

    label(m) {
        return { down: this.w.broken, service: this.w.in_service, out: m.tool ? this.w.tab_out : this.w.working,
            due: this.w.due, ready: this.w.ready }[this.look(m)];
    }

    get kinds() {
        const out = [];
        const seen = {};
        for (const m of this.state.rows) {
            if (!seen[m.kind]) out.push((seen[m.kind] = { name: m.kind, n: 0 }));
            seen[m.kind].n++;
        }
        return out;
    }

    // kind picker and search box narrow the cards before the tab does
    found(m) {
        if (this.state.kind && m.kind !== this.state.kind) return false;
        const q = this.state.q.trim().toLowerCase();
        return !q || [m.name, m.kind, m.with, m.where].join(" ").toLowerCase().includes(q);
    }

    match(m, tab) {
        if (!this.found(m)) return false;
        const l = this.look(m);
        if (tab === "all") return true;
        if (tab === "ready") return l === "ready" || l === "due";
        if (tab === "out") return l === "out";
        return l === "down" || l === "service";
    }

    count(tab) {
        return (this.state.rows || []).filter((m) => this.match(m, tab)).length;
    }

    grouped() {
        const out = [];
        const byKind = {};
        for (const m of this.state.rows.filter((m) => this.match(m, this.state.tab))) {
            const k = m.kind || "-";
            if (!byKind[k]) out.push((byKind[k] = { kind: k, rows: [] }));
            byKind[k].rows.push(m);
        }
        return out;
    }

    async run(method, id) {
        try {
            const res = await this.orm.call("maintenance.equipment", method, [[id]]);
            if (res && typeof res === "object" && res.type) {
                await this.action.doAction(withViews(res), { onClose: () => this.load() });
            } else {
                this.notification.add(this.w.saved, { type: "success" });
            }
        } catch (e) {
            this.notification.add(e.data?.message || e.message, { type: "danger", sticky: true });
        }
        await this.load();
    }

    openRecords() {
        return this.action.doAction("dharti_rental.action_machines", { onClose: () => this.load() });
    }

    openRec(id) {
        return this.action.doAction({ type: "ir.actions.act_window", res_model: "maintenance.equipment", res_id: id,
            views: [[false, "form"]] }, { onClose: () => this.load() });
    }
}

// The same switch in the top bar, so it is there on every screen.
class LangSystray extends Component {
    static props = ["*"];
    static components = { LangSwitch };
    static template = xml`<div class="o_dharti_systray d-flex align-items-center"><LangSwitch compact="true"/></div>`;
}

registry.category("actions").add("dharti_owner_home", OwnerHome);
registry.category("actions").add("dharti_machines_simple", MachinesSimple);
registry.category("systray").add("dharti_lang", { Component: LangSystray }, { sequence: 1 });
