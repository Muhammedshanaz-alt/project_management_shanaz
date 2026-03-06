import frappe
from frappe.model.document import Document
from frappe.utils import nowdate



class ProjectJobContract(Document):

	def validate(self):
		self.validate_dates()
		self.validate_quotation_items()
		self.calculate_totals()
		self.calculate_stock()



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
		self.grand_total = self.net_total


	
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



# CREATE SALES ORDER

@frappe.whitelist()
def create_sales_order(docname):
	today=nowdate()

	doc = frappe.get_doc("Project Job Contract", docname)

	so = frappe.new_doc("Sales Order")
	so.customer = doc.customer

	for row in doc.project_job_items:
		so.append("items", {
			"item_code": row.item_code,
			"qty": row.quantity,
			"rate": row.rate,
			"delivery_date":today,
			
		})

	so.insert()

	frappe.msgprint("Sales Order Created")



# CREATE PROJECT

@frappe.whitelist()
def create_project(docname):

    doc = frappe.get_doc("Project Job Contract", docname)

    project = frappe.new_doc("Project")

    # Use the contract name as project name if no separate project_name field exists
    project.project_name = doc.project_name or doc.name
    project.expected_start_date = doc.start_date
    project.expected_end_date = doc.end_date
    project.customer = doc.customer

    project.flags.ignore_mandatory = True   # ← prevents validation errors on insert
    project.insert(ignore_permissions=True)

    frappe.db.commit()
    frappe.msgprint("Project Created")