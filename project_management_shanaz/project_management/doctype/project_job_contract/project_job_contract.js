// Copyright (c) 2026, shanaz and contributors
// For license information, please see license.txt

// frappe.ui.form.on("Project Job Contract", {
// 	refresh(frm) {

// 	},
// });
frappe.ui.form.on('Project Job Contract', {

    refresh: function(frm) {
        if (frm.doc.workflow_state === "Final Approved") {
            frm.add_custom_button('Create Sales Order', function() {
                frappe.call({
                    method: "project_management_shanaz.project_management.doctype.project_job_contract.project_job_contract.create_sales_order",
                    args: { docname: frm.doc.name },
                    callback: function(r) {
                        frappe.msgprint("Sales Order Created Successfully");
                    }
                });
            });

            frm.add_custom_button('Create Project', function() {
                frappe.call({
                    method: "project_management_shanaz.project_management.doctype.project_job_contract.project_job_contract.create_project",
                    args: { docname: frm.doc.name },
                    callback: function(r) {
                        frappe.msgprint("Project Created Successfully");
                    }
                });
            });
        }
    },

    customer: function(frm) {
        if (!frm.doc.customer) {
            frm.set_value("billing_address", "");
            frm.set_value("phone", "");
            frm.set_value("customer_email", "");
            return;
        }
        frappe.call({
            method: "project_management_shanaz.project_management.doctype.project_job_contract.project_job_contract.get_customer_details",
            args: { customer: frm.doc.customer },
            callback: function(r) {
                if (r.message) {
                    frm.set_value("billing_address", r.message.billing_address);
                    frm.set_value("phone", r.message.phone);
                    frm.set_value("customer_email", r.message.email);
                    frm.refresh_fields();
                } else {
                    frappe.msgprint("No address details found for this customer.");
                }
            }
        });
    },

    start_date: function(frm) {
        calculate_duration(frm);
    },

    end_date: function(frm) {
        calculate_duration(frm);
    }
});


function calculate_duration(frm) {

    if (frm.doc.start_date && frm.doc.end_date) {

        let start = moment(frm.doc.start_date);
        let end = moment(frm.doc.end_date);

        let duration = end.diff(start, "days");

        frm.set_value("duration", duration);

    }

}



frappe.ui.form.on('Project Job Items', {

    quantity: function(frm, cdt, cdn) {
        calculate_row(frm, cdt, cdn);
    },

    rate: function(frm, cdt, cdn) {
        calculate_row(frm, cdt, cdn);
    },

    discount: function(frm, cdt, cdn) {
        calculate_row(frm, cdt, cdn);
    }

});

function calculate_row(frm, cdt, cdn) {

    let row = locals[cdt][cdn];

    row.amount = (row.quantity || 0) * (row.rate || 0);
    row.net_amount = row.amount - (row.discount || 0);

    frm.refresh_field("project_job_items");

    calculate_totals(frm);
}

function calculate_totals(frm){

    let total_amount = 0;
    let total_discount = 0;
    let total_qty = 0;

    frm.doc.project_job_items.forEach(function(row){

        total_amount += row.amount || 0;
        total_discount += row.discount || 0;
        total_qty += row.quantity || 0;

    });

    frm.set_value("total_amount", total_amount);
    frm.set_value("total_discount", total_discount);
    frm.set_value("total_quantity", total_qty);
    frm.set_value("net_total", total_amount - total_discount);
    frm.set_value("grand_total", total_amount - total_discount);

}



frappe.ui.form.on("Material Requirement", {

    item(frm, cdt, cdn) {
        fetch_stock(frm, cdt, cdn);
    },

    warehouse(frm, cdt, cdn) {
        fetch_stock(frm, cdt, cdn);
    },

    required_qty(frm, cdt, cdn) {
        calculate_shortage(frm, cdt, cdn);
    }

});


function fetch_stock(frm, cdt, cdn) {

    let row = locals[cdt][cdn];

    if (!row.item || !row.warehouse) return;

    frappe.call({
        method: "frappe.client.get_value",
        args: {
            doctype: "Bin",
            filters: {
                item_code: row.item,
                warehouse: row.warehouse
            },
            fieldname: ["actual_qty", "reserved_qty"]
        },

        callback: function(r) {

            if (r.message) {

                row.available_stock = r.message.actual_qty || 0;
                row.reserved_qty = r.message.reserved_qty || 0;

                frm.refresh_field("material_requirement");

                calculate_shortage(frm, cdt, cdn);

            }
        }
    });

}


function calculate_shortage(frm, cdt, cdn) {

    let row = locals[cdt][cdn];

    let required = row.required_qty || 0;
    let available = row.available_stock || 0;

    row.shortage_qty = required - available;

    frm.refresh_field("material_requirement");
}


frappe.ui.form.on("Project Job Contract", {
    customer: function(frm) {
        if (!frm.doc.customer) {
            frm.set_value("billing_address", "");
            frm.set_value("phone", "");
            frm.set_value("customer_email", "");
            return;
        }

        frappe.call({
            method: "project_management_shanaz.project_management.doctype.project_job_contract.project_job_contract.get_customer_details",
            args: {
                customer: frm.doc.customer
            },
            callback: function(r) {
                if (r.message) {
                    frm.set_value("billing_address", r.message.billing_address);
                    frm.set_value("phone", r.message.phone);
                    frm.set_value("customer_email", r.message.email); 
                    frm.refresh_fields();
                } else {
                    frappe.msgprint("No address details found for this customer.");
                }
            }
        });
    }
});