/** @odoo-module **/
import { registry } from "@web/core/registry";
import { Component, xml } from "@odoo/owl";
class Pending extends Component { static template = xml`<div class="p-4">Loading…</div>`; static props = ["*"]; }
registry.category("actions").add("dharti_owner_board", Pending);
registry.category("actions").add("dharti_dispatch_board", Pending);
