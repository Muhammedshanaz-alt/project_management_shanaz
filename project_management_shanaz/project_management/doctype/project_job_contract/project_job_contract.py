import frappe
from frappe.model.document import Document
from frappe.utils import nowdate



class ProjectJobContract(Document):

	def validate(self):
		self.validate_dates()
		self.validate_quotation_items()
		self.calculate_totals()
		self.calculate_stock()


	def on_update(self):                        
		if self.workflow_state == "Final Approved":
			frappe.enqueue(
				"project_management_shanaz.project_management.doctype.project_job_contract.project_job_contract.calculate_material_shortage_bg",
				docname=self.name,
				queue="long"
			)



	# DATE VALIDATION

	def validate_dates(self):
		if self.start_date and self.end_date:
			if self.end_date < self.start_date:
				frappe.throw("End date cannot be earlier than Start date")



	# QUOTATION VALIDATION

	def validate_quotation_items(self):

		for row in self.project_job_items:

			if not row.quotation:
				continue

			quotation = frappe.get_doc("Quotation", row.quotation)

			quotation_items = {}

			for item in quotation.items:
				quotation_items[item.item_code] = item.qty

			# Item must exist in quotation
			if row.item_code not in quotation_items:
				frappe.throw(
					f"Row {row.idx}: Item {row.item_code} not present in quotation {row.quotation}"
				)

			# Quantity cannot exceed quotation quantity
			if (row.quantity or 0) > quotation_items[row.item_code]:
				frappe.throw(
					f"Row {row.idx}: Quantity greater than quotation quantity for item {row.item_code}"
				)



	# AMOUNT CALCULATIONS

	def calculate_totals(self):

		total_amount = 0
		total_discount = 0
		total_qty = 0

		for row in self.project_job_items:

			if not row.task_description:
				frappe.throw(f"Task description missing in row {row.idx}")

			qty = row.quantity or 0
			rate = row.rate or 0
			discount = row.discount or 0

			row.amount = qty * rate
			row.net_amount = row.amount - discount

			total_amount += row.amount
			total_discount += discount
			total_qty += qty

		if total_amount == 0:
			frappe.throw("Total quotation value cannot be zero")

		self.total_quantity = total_qty
		self.total_amount = total_amount
		self.total_discount = total_discount
		self.net_total = total_amount - total_discount
		self.vat = self.net_total * 0.05
		self.grand_total = self.net_total + self.vat


	
	# STOCK CALCULATION

	def calculate_stock(self):

		if not self.material_requirement:
			return

		for row in self.material_requirement:

			if not row.item or not row.warehouse:
				continue

			bin_data = frappe.db.get_value(
				"Bin",
				{
					"item_code": row.item,
					"warehouse": row.warehouse
				},
				["actual_qty", "reserved_qty"],
				as_dict=True
			)

			if bin_data:
				row.available_stock = bin_data.actual_qty or 0
				row.reserved_qty = bin_data.reserved_qty or 0
			else:
				row.available_stock = 0
				row.reserved_qty = 0

			required_qty = row.required_qty or 0

			# Shortage cannot be negative
			row.shortage_qty = max(required_qty - row.available_stock, 0)



# FETCH CUSTOMER ADDRESS / PHONE / EMAIL

@frappe.whitelist()
def get_customer_details(customer):

	customer_doc = frappe.get_doc("Customer", customer)

	billing_address = ""
	phone = ""
	email = ""

	primary_address_name = customer_doc.customer_primary_address

	if not primary_address_name:
		primary_address_name = frappe.db.get_value(
			"Dynamic Link",
			{
				"link_doctype": "Customer",
				"link_name": customer,
				"parenttype": "Address"
			},
			"parent"
		)

	if primary_address_name:

		addr = frappe.get_doc("Address", primary_address_name)

		parts = list(filter(None, [
			addr.address_line1,
			addr.address_line2,
			addr.city,
			addr.state,
			addr.pincode,
			addr.country
		]))

		billing_address = ", ".join(parts)

		phone = addr.phone or ""
		email = addr.email_id or ""

	return {
		"billing_address": billing_address,
		"phone": phone,
		"email": email
	}



# Sales order creation
@frappe.whitelist()
def create_sales_order(docname):
    today = nowdate()

    doc = frappe.get_doc("Project Job Contract", docname)

    #  Check if already exists 
    existing = frappe.db.sql("""
        SELECT name FROM `tabSales Order`
        WHERE title = %s AND docstatus != 2
        LIMIT 1
    """, docname)

    if existing:
        frappe.msgprint(f"Sales Order {existing[0][0]} already exists for this contract.")
        return

    default_warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")

    so = frappe.new_doc("Sales Order")
    so.customer = doc.customer
    so.delivery_date = today
    so.title = docname

    for row in doc.project_job_items:
        so.append("items", {
            "item_code": row.item_code,
            "qty": row.quantity,
            "rate": row.rate,
            "delivery_date": today,
            "warehouse": default_warehouse or ""
        })

    so.insert(ignore_mandatory=True)
    frappe.db.commit()
    frappe.msgprint("Sales Order Created Successfully")





# Project Creation
@frappe.whitelist()
def create_project(docname):

    doc = frappe.get_doc("Project Job Contract", docname)

    #  Check if already exists 
    existing = frappe.db.sql("""
        SELECT name FROM `tabProject`
        WHERE project_name = %s
        LIMIT 1
    """, docname)

    if existing:
        frappe.msgprint(f"Project {existing[0][0]} already exists for this contract.")
        return

    project = frappe.new_doc("Project")
    project.project_name = docname
    project.expected_start_date = doc.start_date
    project.expected_end_date = doc.end_date
    project.customer = doc.customer

    project.flags.ignore_mandatory = True
    project.insert(ignore_permissions=True)

    frappe.db.commit()
    frappe.msgprint("Project Created Successfully")




@frappe.whitelist()
def check_creation_status(docname):
    # Check if Sales Order exists
    so_exists = frappe.db.sql("""
        SELECT name FROM `tabSales Order`
        WHERE title = %s AND docstatus != 2
        LIMIT 1
    """, docname)

    # Check if Project exists
    project_exists = frappe.db.sql("""
        SELECT name FROM `tabProject`
        WHERE project_name = %s
        LIMIT 1
    """, docname)

    return {
        "so_exists": so_exists[0][0] if so_exists else None,
        "project_exists": project_exists[0][0] if project_exists else None
    }







# BACKGROUND JOB - Calculate material shortage

def calculate_material_shortage_bg(docname):
    frappe.set_user("Administrator")
    
    rows = frappe.db.get_all(
        "Material Requirement",
        filters={"parent": docname},
        fields=["name", "item", "warehouse", "required_qty"]
    )

    for row in rows:
        if not row.item or not row.warehouse:
            continue

        bin_data = frappe.db.get_value(
            "Bin",
            {"item_code": row.item, "warehouse": row.warehouse},
            ["actual_qty", "reserved_qty"],
            as_dict=True
        )

        available_stock = bin_data.actual_qty or 0 if bin_data else 0
        reserved_qty = bin_data.reserved_qty or 0 if bin_data else 0
        shortage_qty = max((row.required_qty or 0) - available_stock, 0)

        frappe.db.sql("""
            UPDATE `tabMaterial Requirement`
            SET available_stock = %s,
                reserved_qty = %s,
                shortage_qty = %s
            WHERE name = %s
        """, (available_stock, reserved_qty, shortage_qty, row.name))

    frappe.db.commit()


# SCHEDULED JOB - Daily reminder for contracts ending in 7 days

def send_contract_expiry_reminders():
    from frappe.utils import today, add_days

    target_date = add_days(today(), 7)

    contracts = frappe.db.get_all(
        "Project Job Contract",
        filters={
            "end_date": target_date,
            "workflow_state": "Final Approved"
        },
        fields=["name", "project_name", "end_date", "project_manager", "supervisor", "customer"]
    )

    for contract in contracts:
        recipients = []

        # Get Project Manager email
        if contract.project_manager:
            pm_email = frappe.db.get_value("User", contract.project_manager, "email")
            if pm_email:
                recipients.append(pm_email)

        # Get Supervisor email
        if contract.supervisor:
            sv_email = (
                frappe.db.get_value("Employee", contract.supervisor, "prefered_email") or
                frappe.db.get_value("Employee", contract.supervisor, "company_email")
            )
            if sv_email:
                recipients.append(sv_email)

        if recipients:
            frappe.sendmail(
                recipients=recipients,
                subject=f"Contract Expiry Reminder: {contract.name}",
                message=f"""
                    <p>Dear Team,</p>
                    <p>This is a reminder that the following contract is ending in <strong>7 days</strong>:</p>
                    <ul>
                        <li><strong>Contract:</strong> {contract.name}</li>
                        <li><strong>Project:</strong> {contract.project_name}</li>
                        <li><strong>Customer:</strong> {contract.customer}</li>
                        <li><strong>End Date:</strong> {contract.end_date}</li>
                    </ul>
                    <p>Please take necessary action.</p>
                """
            )