from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    # Hamyon va moliya
    path("wallet/", views.wallet, name="wallet"),
    path("wallet/deposit/", views.deposit_create, name="deposit_create"),
    path("wallet/withdraw/", views.withdraw_create, name="withdraw_create"),
    # Xususiy chatlar
    path("chat/", views.chat_list, name="chat_list"),
    path("chat/<str:username>/", views.chat_detail, name="chat_detail"),
    # Ticketlar
    path("tickets/", views.ticket_list, name="ticket_list"),
    path("tickets/new/", views.ticket_create, name="ticket_create"),
    path("tickets/<int:pk>/", views.ticket_detail, name="ticket_detail"),
    # Shikoyatlar
    path("report/", views.report_create, name="report_create"),
    # Takliflar va zakaz hayoti
    path(
        "order/<int:order_pk>/bid/",
        views.bid_create,
        name="bid_create",
    ),
    path("bid/<int:pk>/accept/", views.bid_accept, name="bid_accept"),
    path("order/<int:pk>/deliver/", views.deliver_order, name="deliver_order"),
    path("order/<int:pk>/approve/", views.approve_delivery, name="approve_delivery"),
    path("order/<int:pk>/dispute/", views.dispute_open, name="dispute_open"),
    path(
        "order/<int:order_pk>/milestone/",
        views.milestone_create,
        name="milestone_create",
    ),
    path(
        "milestone/<int:pk>/submit/",
        views.milestone_submit,
        name="milestone_submit",
    ),
    path(
        "milestone/<int:pk>/approve/",
        views.milestone_approve,
        name="milestone_approve",
    ),
    # Staff panel
    path("staff/", views.staff_dashboard, name="staff_dashboard"),
    path("staff/users/", views.staff_users, name="staff_users"),
    path("staff/reports/", views.staff_reports, name="staff_reports"),
    path("staff/disputes/", views.staff_disputes, name="staff_disputes"),
    path("staff/finance/", views.staff_finance, name="staff_finance"),
    path("staff/tickets/", views.staff_tickets, name="staff_tickets"),
    path("staff/settings/", views.staff_settings, name="staff_settings"),
    path("staff/audit/", views.staff_audit, name="staff_audit"),
]
