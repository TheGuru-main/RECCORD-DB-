"""Approved worker roles per sector, with the roles that may not open the checkout calculator.

Keys are stable and sector-scoped (retail.cashier and hospitality.cashier are different roles).
Labels are for the screen. A worker's own label is display only and never changes permissions.
"""

from __future__ import annotations

EDUCATION_ROLES = (
    ("education.head_teacher", "Head teacher"),
    ("education.class_teacher", "Class teacher"),
    ("education.subject_teacher", "Subject teacher"),
    ("education.bursar", "Bursar"),
    ("education.admissions_officer", "Admissions officer"),
    ("education.records_officer", "Records officer"),
    ("education.examinations_officer", "Examinations officer"),
    ("education.librarian", "Librarian"),
    ("education.welfare_officer", "Welfare officer"),
    ("education.boarding_officer", "Boarding officer"),
    ("education.security", "Security"),
    ("education.prefect", "Prefect"),
    ("education.sug_officer", "SUG officer"),
    ("education.registrar", "Registrar"),
    ("education.lecturer", "Lecturer"),
    ("education.health_management", "Health management"),
    ("education.head_of_department", "Head of department"),
    ("education.dean_or_faculty_officer", "Dean or faculty officer"),
    ("education.course_adviser", "Course adviser"),
    ("education.ict_officer", "ICT officer"),
    ("education.students_affairs_officer", "Students' affairs officer"),
    ("education.research_supervisor", "Research supervisor"),
)

RETAIL_ROLES = (
    ("retail.store_manager", "Store manager"),
    ("retail.cashier", "Cashier"),
    ("retail.inventory_clerk", "Inventory clerk"),
    ("retail.purchasing_officer", "Purchasing officer"),
    ("retail.supplier_relations_officer", "Supplier relations officer"),
    ("retail.sales_supervisor", "Sales supervisor"),
    ("retail.branch_manager", "Branch manager"),
    ("retail.accountant", "Accountant"),
    ("retail.dispatch_officer", "Dispatch officer"),
    ("retail.customer_service_officer", "Customer service officer"),
)

HOSPITALITY_ROLES = (
    ("hospitality.general_manager", "General manager"),
    ("hospitality.front_desk_receptionist", "Front desk receptionist"),
    ("hospitality.housekeeping_supervisor", "Housekeeping supervisor"),
    ("hospitality.housekeeper", "Housekeeper"),
    ("hospitality.restaurant_supervisor", "Restaurant supervisor"),
    ("hospitality.waiter", "Waiter"),
    ("hospitality.chef", "Chef"),
    ("hospitality.storekeeper", "Storekeeper"),
    ("hospitality.accountant", "Accountant"),
    ("hospitality.maintenance_technician", "Maintenance technician"),
    ("hospitality.eatery", "Eatery"),
    ("hospitality.bar", "Bar"),
)

ROLE_LABELS: dict[str, str] = {code: label for code, label in EDUCATION_ROLES + RETAIL_ROLES + HOSPITALITY_ROLES}

# Teacher and lecturer screens do not open the checkout calculator.
NO_CHECKOUT_ROLES = frozenset({
    "education.class_teacher",
    "education.subject_teacher",
    "education.lecturer",
})

SECTOR_LABELS = {"education": "Education", "retail": "Retail", "hospitality": "Hospitality", "general": "General"}
