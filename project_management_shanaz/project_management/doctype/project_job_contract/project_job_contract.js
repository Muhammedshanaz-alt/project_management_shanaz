// Copyright (c) 2026, shanaz and contributors
// For license information, please see license.txt

// frappe.ui.form.on("Project Job Contract", {
// 	refresh(frm) {

// 	},
// });
frappe.ui.form.on('Project Job Contract', {

refresh: function(frm) {
    if (frm.doc.workflow_state === "Final Approved") {

        
        frappe.call({
            method: "project_management_shanaz.project_management.doctype.project_job_contract.project_job_contract.check_creation_status",
            args: { docname: frm.doc.name },
            callback: function(r) {
                if (r.message) {
                    let so_exists = r.message.so_exists;
                    let project_exists = r.message.project_exists;

                    //Button 1 — Create Sales Order / View Sales Order
                    if (!so_exists) {
                        frm.add_custom_button('Create Sales Order', function() {
                            frappe.call({
                                method: "project_management_shanaz.project_management.doctype.project_job_contract.project_job_contract.create_sales_order",
                                args: { docname: frm.doc.name },
                                callback: function(r) {
                                    frappe.msgprint("Sales Order Created Successfully");
                                    frm.refresh(); 
                                }
                            });
                        });
                    } else {
                       
                        frm.add_custom_button('View Sales Order', function() {
                            frappe.set_route('Form', 'Sales Order', so_exists);
                        });
                    }
                   //Button 2 — Create Project / View Project     
                   
                    if (!project_exists) {
                        frm.add_custom_button('Create Project', function() {
                            frappe.call({
                                method: "project_management_shanaz.project_management.doctype.project_job_contract.project_job_contract.create_project",
                                args: { docname: frm.doc.name },
                                callback: function(r) {
                                    frappe.msgprint("Project Created Successfully");
                                    frm.refresh(); 
                                }
                            });
                        });
                    } else {
                        // Show linked Project button
                        frm.add_custom_button('View Project', function() {
                            frappe.set_route('Form', 'Project', project_exists);
                        });
                    }

                    // View Stock Shortage always visible 
                    frm.add_custom_button('View Stock Shortage', function() {
                        let rows = frm.doc.material_requirement || [];
                        if (!rows.length) {
                            frappe.msgprint("No material requirements found.");
                            return;
                        }

                        let table_rows = rows.map(row => `
                            <tr>
                                <td>${row.item || ''}</td>
                                <td>${row.warehouse || ''}</td>
                                <td>${row.required_qty || 0}</td>
                                <td>${row.available_stock || 0}</td>
                                <td>${row.reserved_qty || 0}</td>
                                <td style="color:${(row.shortage_qty > 0) ? 'red' : 'green'}">
                                    ${row.shortage_qty || 0}
                                </td>
                            </tr>
                        `).join('');

                        frappe.msgprint({
                            title: 'Stock Shortage Report',
                            message: `
                                <table class="table table-bordered">
                                    <thead>
                                        <tr>
                                            <th>Item</th>
                                            <th>Warehouse</th>
                                            <th>Required Qty</th>
                                            <th>Available Stock</th>
                                            <th>Reserved Qty</th>
                                            <th>Shortage Qty</th>
                                        </tr>
                                    </thead>
                                    <tbody>${table_rows}</tbody>
                                </table>
                            `,
                            wide: true
                        });
                    });
                }
            }
        });
    }
},
    //Customer Details fetching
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

//Day Duration calculation


function calculate_duration(frm) {

    if (frm.doc.start_date && frm.doc.end_date) {

        let start = moment(frm.doc.start_date);
        let end = moment(frm.doc.end_date);

        let duration = end.diff(start, "days");

        frm.set_value("duration", duration);

    }

}

//Finance Calculations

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

    let net_total = total_amount - total_discount;
    let vat = net_total * 0.05;          
    let grand_total = net_total + vat;   

    frm.set_value("total_amount", total_amount);
    frm.set_value("total_discount", total_discount);
    frm.set_value("total_quantity", total_qty);
    frm.set_value("net_total", net_total);
    frm.set_value("vat", vat);           
    frm.set_value("grand_total", grand_total); 

}

//auto-fetching stock details in the Material Requirement child table.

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


// function calculate_shortage(frm, cdt, cdn) {

//     let row = locals[cdt][cdn];

//     let required = row.required_qty || 0;
//     let available = row.available_stock || 0;

//     row.shortage_qty = required - available;

//     frm.refresh_field("material_requirement");
// }


// frappe.ui.form.on("Project Job Contract", {
//     customer: function(frm) {
//         if (!frm.doc.customer) {
//             frm.set_value("billing_address", "");
//             frm.set_value("phone", "");
//             frm.set_value("customer_email", "");
//             return;
//         }

//         frappe.call({
//             method: "project_management_shanaz.project_management.doctype.project_job_contract.project_job_contract.get_customer_details",
//             args: {
//                 customer: frm.doc.customer
//             },
//             callback: function(r) {
//                 if (r.message) {
//                     frm.set_value("billing_address", r.message.billing_address);
//                     frm.set_value("phone", r.message.phone);
//                     frm.set_value("customer_email", r.message.email); 
//                     frm.refresh_fields();
//                 } else {
//                     frappe.msgprint("No address details found for this customer.");
//                 }
//             }
//         });
//     }
// });