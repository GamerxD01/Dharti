/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState, xml } from "@odoo/owl";

const inr = (n) => "₹" + Math.round(n || 0).toLocaleString("en-IN");
const PERIODS = [["today", "Today"], ["week", "This week"], ["season", "This season"]];

class OwnerBoard extends Component {
    static props = ["*"];
    static template = xml`
<div class="o_dharti o_dharti_owner">
  <header class="dh-head">
    <div>
      <div class="dh-eyebrow">Dharti Agri Rentals</div>
      <h1>How the business is doing</h1>
      <div class="dh-sub" t-if="state.data">
        <t t-esc="state.data.start"/> to <t t-esc="state.data.end"/>
      </div>
    </div>
    <div class="dh-tabs" role="tablist">
      <t t-foreach="periods" t-as="p" t-key="p[0]">
        <button role="tab" t-att-aria-selected="state.period === p[0] ? 'true' : 'false'"
                t-att-class="state.period === p[0] ? 'on' : ''" t-on-click="() => this.load(p[0])"><t t-esc="p[1]"/></button>
      </t>
    </div>
  </header>

  <t t-if="state.data">
    <t t-set="d" t-value="state.data"/>
    <section class="dh-figures">
      <div><span>Billed</span><strong class="dh-num" t-esc="inr(d.billed)"/></div>
      <div><span>Collected</span><strong class="dh-num" t-esc="inr(d.collected)"/></div>
      <div class="owed"><span>Still owed</span><strong class="dh-num" t-esc="inr(d.owed)"/>
        <small><t t-esc="d.owed_farmers"/> farmers, all time</small></div>
      <div><span>Jobs finished</span><strong class="dh-num" t-esc="d.jobs"/><small><t t-esc="d.acres"/> acres</small></div>
    </section>

    <section class="dh-attn" t-if="attention.length">
      <t t-foreach="attention" t-as="a" t-key="a.label">
        <button class="dh-chip" t-att-class="a.tone" t-on-click="() => this.open(a.action)">
          <span class="dh-num" t-esc="a.count"/> <t t-esc="a.label"/>
        </button>
      </t>
    </section>

    <div class="dh-cols">
      <section class="dh-ledger">
        <h2>Machines <small>income and running cost from job records, diesel fills and loan EMIs</small></h2>
        <table class="dh-table">
          <thead><tr><th>Machine</th><th class="r">Jobs</th><th>Busy</th><th class="r">Income</th>
            <th class="r">Diesel</th><th class="r">Operator</th><th class="r">EMI</th><th class="r">Net</th></tr></thead>
          <tbody>
            <tr t-foreach="d.machines" t-as="m" t-key="m.id" t-on-click="() => this.openRecord('maintenance.equipment', m.id)">
              <td><div class="dh-strong"><t t-esc="m.name"/></div>
                <small t-att-class="m.status !== 'ready' ? 'bad' : (m.service_due ? 'warn' : '')">
                  <t t-if="m.status === 'down'">Broken down</t>
                  <t t-elif="m.status === 'service'">In service</t>
                  <t t-elif="m.service_due">Service overdue</t>
                  <t t-elif="m.has_interval"><t t-esc="m.kind"/> · service in <t t-esc="m.to_service"/> h</t>
                  <t t-else=""><t t-esc="m.kind"/></t>
                </small></td>
              <td class="r dh-num" t-esc="m.jobs"/>
              <td><div class="dh-bar" t-att-title="m.busy_pct + '% of working hours'"><i t-att-style="'width:' + m.busy_pct + '%'"/></div>
                <small class="dh-num"><t t-esc="m.busy_pct"/>%</small></td>
              <td class="r dh-num" t-esc="inr(m.income)"/>
              <td class="r dh-num" t-esc="inr(m.diesel)"/>
              <td class="r dh-num" t-esc="inr(m.operator)"/>
              <td class="r dh-num" t-esc="inr(m.emi)"/>
              <td t-att-class="'r dh-num dh-strong ' + (m.net &lt; 0 ? 'bad' : '')" t-esc="inr(m.net)"/>
            </tr>
             <tr t-if="!d.machines.length"><td colspan="8" class="dh-empty">No machines yet. Add them under Setup.</td></tr>
          </tbody>
        </table>
      </section>

      <section class="dh-ledger">
        <h2>Owed by village</h2>
        <table class="dh-table">
          <tbody>
            <tr t-foreach="d.villages" t-as="v" t-key="v.village">
              <td><div class="dh-strong" t-esc="v.village"/><small><t t-esc="v.farmers"/> farmers</small></td>
              <td style="width:40%"><div class="dh-bar owe"><i t-att-style="'width:' + (maxOwed ? v.owed / maxOwed * 100 : 0) + '%'"/></div></td>
              <td class="r dh-num dh-strong" t-esc="inr(v.owed)"/>
            </tr>
            <tr t-if="!d.villages.length"><td colspan="3" class="dh-empty">Nobody owes anything.</td></tr>
          </tbody>
        </table>
        <h2 class="dh-gap">Loan EMIs, next 30 days <small t-if="d.emis.length"><t t-esc="inr(d.emis_total)"/></small></h2>
        <table class="dh-table">
          <tbody>
            <tr t-foreach="d.emis" t-as="e" t-key="e.id" t-on-click="() => this.openRecord('maintenance.equipment', e.id)">
              <td><div class="dh-strong" t-esc="e.name"/><small t-att-class="e.days &lt;= 7 ? 'warn' : ''">
                <t t-if="e.days === 0">due today</t><t t-else="">in <t t-esc="e.days"/> days · <t t-esc="e.date"/></t></small></td>
              <td class="r dh-num dh-strong" t-esc="inr(e.amount)"/>
            </tr>
            <tr t-if="!d.emis.length"><td colspan="2" class="dh-empty">No EMIs due. Add a machine's loan on its form.</td></tr>
          </tbody>
        </table>
      </section>
    </div>

    <footer class="dh-share">
      <button class="dh-btn" t-on-click="copySummary">Copy summary for WhatsApp</button>
      <button class="dh-btn ghost" t-on-click="downloadCsv">Download CSV</button>
      <button class="dh-btn ghost" t-on-click="() => window.print()">Print</button>
    </footer>
  </t>
</div>`;

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.periods = PERIODS;
        this.inr = inr;
        this.window = window;
        this.state = useState({ period: "week", data: null });
        onWillStart(() => this.load("week"));
    }

    async load(period) {
        this.state.period = period;
        this.state.data = await this.orm.call("dharti.board", "owner_data", [], { period });
    }

    get maxOwed() {
        return Math.max(0, ...(this.state.data?.villages || []).map((v) => v.owed));
    }

    get attention() {
        const a = this.state.data.attention, out = [];
        const add = (count, label, tone, action) => count && out.push({ count, label, tone, action });
        add(a.needs_staff, "messages need a person", "bad", ["dharti_rental.action_inbox", { search_default_needs_staff: 1 }]);
        add(a.down.length, "machine(s) broken down", "bad", ["dharti_rental.action_maint_requests", {}]);
        add(a.queue, "waiting in the queue", "", ["dharti_rental.action_booking_queue", {}]);
        add(a.to_bill, "jobs to bill", "warn", ["dharti_rental.action_booking_all", { search_default_to_bill: 1 }]);
        add(a.tools_late, "tools late", "warn", ["dharti_rental.action_tool_loans", { search_default_late: 1 }]);
        add(a.service_due.length, "service due", "warn", ["dharti_rental.action_machines", {}]);
        add(a.parts_low, "spare parts to buy", "warn", ["dharti_rental.action_spare_parts", { search_default_low: 1 }]);
        add(a.emi_week, "EMI(s) due this week", "warn", ["dharti_rental.action_machines", {}]);
        add(a.not_delivered, "messages not delivered", "warn", ["dharti_rental.action_inbox", { search_default_failed: 1 }]);
        add(a.in_field, "in the field now", "", ["dharti_rental.action_booking_all", { search_default_in_field: 1 }]);
        return out;
    }

    open([xmlid, ctx]) {
        this.action.doAction(xmlid, { additionalContext: ctx });
    }

    openRecord(model, id) {
        this.action.doAction({ type: "ir.actions.act_window", res_model: model, res_id: id, views: [[false, "form"]] });
    }

    summaryText() {
        const d = this.state.data, label = PERIODS.find((p) => p[0] === d.period)[1];
        const lines = [`Dharti Agri Rentals, ${label.toLowerCase()} (${d.start} to ${d.end})`,
            `Billed ${inr(d.billed)} · Collected ${inr(d.collected)} · Owed ${inr(d.owed)}`,
            `${d.jobs} jobs, ${d.acres} acres`, "", "Machines (net):"];
        d.machines.forEach((m) => lines.push(`${m.name}: ${inr(m.net)} (busy ${m.busy_pct}%)`));
        if (d.emis.length) {
            lines.push("", `Loan EMIs next 30 days: ${inr(d.emis_total)}`);
            d.emis.forEach((e) => lines.push(`${e.name}: ${inr(e.amount)} on ${e.date}`));
        }
        if (d.villages.length) {
            lines.push("", "Owed by village:");
            d.villages.forEach((v) => lines.push(`${v.village}: ${inr(v.owed)}`));
        }
        return lines.join("\n");
    }

    async copySummary() {
        try {
            await navigator.clipboard.writeText(this.summaryText());
            this.notification.add("Summary copied. Paste it into WhatsApp.", { type: "success" });
        } catch {
            this.notification.add("Could not copy. Use Download CSV instead.", { type: "warning" });
        }
    }

    downloadCsv() {
        const d = this.state.data;
        const q = (v) => `"${String(v).replace(/"/g, '""')}"`;
        const rows = [["machine", "kind", "jobs", "busy_pct", "income", "diesel", "operator_pay", "emi", "net"]];
        d.machines.forEach((m) => rows.push([m.name, m.kind, m.jobs, m.busy_pct, m.income, m.diesel, m.operator, m.emi, m.net]));
        rows.push([], ["village", "farmers_owing", "owed"]);
        d.villages.forEach((v) => rows.push([v.village, v.farmers, v.owed]));
        const blob = new Blob([rows.map((r) => r.map(q).join(",")).join("\n")], { type: "text/csv" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `dharti-${d.period}-${d.end}.csv`;
        a.click();
        URL.revokeObjectURL(a.href);
    }
}

class DispatchBoard extends Component {
    static props = ["*"];
    static template = xml`
<div class="o_dharti o_dharti_board">
  <header class="dh-head">
    <div>
      <div class="dh-eyebrow">Machine board</div>
      <h1 t-esc="state.data ? state.data.label : ''"/>
      <div class="dh-sub">Hatched part is the drive to the field. Nothing here can overlap: the database refuses it.</div>
    </div>
    <div class="dh-tabs">
      <button t-on-click="() => this.shift(-1)" aria-label="Previous day">‹</button>
      <button t-on-click="() => this.shift(0)">Today</button>
      <button t-on-click="() => this.shift(1)" aria-label="Next day">›</button>
    </div>
  </header>
  <div class="dh-boardwrap" t-if="state.data">
    <section class="dh-timeline">
      <div class="dh-trow dh-hours">
        <div class="dh-mname"/>
        <div class="dh-track">
          <t t-foreach="state.data.hours" t-as="h" t-key="h">
            <span t-att-style="'left:' + ((h - state.data.hours[0]) / (state.data.hours.length - 1) * 100) + '%'"><t t-esc="h"/></span>
          </t>
        </div>
      </div>
      <div class="dh-trow" t-foreach="state.data.rows" t-as="r" t-key="r.id">
        <div class="dh-mname"><div class="dh-strong" t-esc="r.name"/>
          <small t-att-class="r.status !== 'ready' ? 'bad' : ''" t-esc="r.status === 'ready' ? r.kind : (r.status === 'down' ? 'Broken down' : 'In service')"/></div>
        <div t-att-class="'dh-track' + (r.status !== 'ready' ? ' off' : '')">
          <t t-foreach="state.data.hours" t-as="h" t-key="h">
            <i class="dh-grid" t-att-style="'left:' + ((h - state.data.hours[0]) / (state.data.hours.length - 1) * 100) + '%'"/>
          </t>
          <div t-if="state.data.now !== null" class="dh-now" t-att-style="'left:' + state.data.now + '%'"/>
          <button t-foreach="r.blocks" t-as="b" t-key="b.ref + r.id" t-att-class="'dh-block s-' + b.state"
                  t-att-style="'left:' + b.left + '%;width:' + b.width + '%;--travel:' + b.travel + '%'"
                  t-att-title="b.ref + ' · ' + b.farmer + ' · ' + b.village + ' · ' + b.start + '–' + b.end + (b.operator ? ' · ' + b.operator : '')"
                  t-on-click="() => this.openBooking(b.booking_id)">
            <span><t t-esc="b.start"/> <t t-esc="b.farmer"/></span>
          </button>
        </div>
      </div>
      <div t-if="!state.data.rows.length" class="dh-empty">No machines yet.</div>
    </section>
    <aside class="dh-ledger dh-queue">
      <h2>Queue <small>oldest first</small></h2>
      <ol>
        <li t-foreach="state.data.queue" t-as="q" t-key="q.id">
          <span class="dh-num dh-pos" t-esc="q.pos"/>
          <div class="dh-qbody" t-on-click="() => this.openBooking(q.id)">
            <div class="dh-strong" t-esc="q.farmer"/>
            <small><t t-esc="q.service"/> · <t t-esc="q.village"/><t t-if="q.rain"> · waiting for rain</t></small>
          </div>
          <button class="dh-btn small" t-if="!q.rain" t-att-disabled="state.busy" t-on-click="() => this.schedule(q.id)">Schedule</button>
        </li>
        <li t-if="!state.data.queue.length" class="dh-empty">Nobody is waiting.</li>
      </ol>
    </aside>
  </div>
</div>`;

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = useState({ data: null, day: null, busy: false });
        onWillStart(() => this.load());
    }

    async load(day = null) {
        this.state.data = await this.orm.call("dharti.board", "machine_day", [], { day });
        this.state.day = this.state.data.day;
    }

    shift(n) {
        if (!n) return this.load();
        const d = new Date(this.state.day + "T00:00:00");
        d.setDate(d.getDate() + n);
        const pad = (x) => String(x).padStart(2, "0");
        return this.load(`${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`);
    }

    async schedule(id) {
        this.state.busy = true;
        try {
            await this.orm.call("dharti.booking", "action_schedule", [[id]]);
            this.notification.add("Scheduled and farmer told.", { type: "success" });
        } catch (e) {
            this.notification.add(e.data?.message || e.message, { type: "danger", sticky: true });
        } finally {
            this.state.busy = false;
            await this.load(this.state.day);
        }
    }

    openBooking(id) {
        this.action.doAction({ type: "ir.actions.act_window", res_model: "dharti.booking", res_id: id,
            views: [[false, "form"]] }, { onClose: () => this.load(this.state.day) });
    }
}

registry.category("actions").add("dharti_owner_board", OwnerBoard);
registry.category("actions").add("dharti_dispatch_board", DispatchBoard);
