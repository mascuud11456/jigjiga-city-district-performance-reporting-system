from django.urls import path

from apps.accounts import views as auth
from apps.accounts.delegation import DelegationView
from apps.accounts.manage import AccountActionView, AccountListView
from apps.analytics import views as an
from apps.audit import views as audit
from apps.catalog.views import TargetView
from apps.common.admin_site import site as admin_site
from apps.notifications.views import MyNotificationsView
from apps.ops.views import StorageStatusView
from apps.reports import views as rep
from apps.submissions import views as sub

api = [
    # auth
    path("auth/csrf/", auth.CsrfView.as_view()),
    path("auth/login/", auth.LoginView.as_view()),
    path("auth/mfa/setup/", auth.MfaSetupView.as_view()),
    path("auth/mfa/email/", auth.MfaEmailView.as_view()),
    path("auth/mfa/verify/", auth.MfaVerifyView.as_view()),
    path("auth/logout/", auth.LogoutView.as_view()),
    path("auth/me/", auth.MeView.as_view()),
    path("auth/password/", auth.PasswordChangeView.as_view()),
    path("delegations/", DelegationView.as_view()),
    path("accounts/", AccountListView.as_view()),
    path("accounts/<int:pk>/", AccountActionView.as_view()),
    path("targets/", TargetView.as_view()),
    # officer
    path("forms/", sub.FormView.as_view()),
    path("submissions/", sub.SubmitView.as_view()),
    path("submissions/mine/", sub.MySubmissionsView.as_view()),
    path("submissions/<int:pk>/receipt/", sub.ReceiptView.as_view()),
    path("submissions/<int:pk>/corrections/", sub.CorrectionCreateView.as_view()),
    path("corrections/mine/", sub.MyCorrectionsView.as_view()),
    path("corrections/<int:pk>/propose/", sub.CorrectionProposeView.as_view()),
    # leadership
    path("data/submissions/", sub.SubmissionListView.as_view()),
    path("data/submissions/<int:pk>/", sub.SubmissionDetailView.as_view()),
    path("attachments/<int:pk>/link/", sub.AttachmentLinkView.as_view()),
    path("corrections/", sub.CorrectionListView.as_view()),
    path("corrections/<int:pk>/reopen/", sub.CorrectionReopenView.as_view()),
    path("corrections/<int:pk>/decide/", sub.CorrectionDecideView.as_view()),
    path("deletions/", sub.DeletionRequestView.as_view()),
    path("deletions/<int:pk>/decide/", sub.DeletionDecideView.as_view()),
    path("dashboard/", an.DashboardView.as_view()),
    path("dashboard/drilldown/", an.DrilldownView.as_view()),
    path("dashboard/trend/", an.IndicatorTrendView.as_view()),
    path("evaluations/recompute/", an.RecomputeView.as_view()),
    path("periods/", an.PeriodsView.as_view()),
    path("catalog/", an.CatalogView.as_view()),
    path("reports/", rep.ReportListCreateView.as_view()),
    path("reports/<int:pk>/export/", rep.ReportExportView.as_view()),
    path("reports/<int:pk>/approve/", rep.ReportApproveView.as_view()),
    path("files/<str:token>/", sub.SignedDownloadView.as_view()),
    path("audit/", audit.AuditLogView.as_view()),
    path("audit/verify/", audit.AuditVerifyView.as_view()),
    path("ops/storage/", StorageStatusView.as_view()),
    path("notifications/", MyNotificationsView.as_view()),
]

urlpatterns = [
    path("admin/", admin_site.urls),
    path("verify/<str:token>/", rep.verify_page, name="verify"),
    *[path(f"api/{p.pattern}", p.callback, name=p.name) for p in api],
]
