from django.urls import path

from .views import ApproveRowView, BatchReviewRowsView, RejectRowView

urlpatterns = [
    path("batches/<int:batch_id>/rows/", BatchReviewRowsView.as_view(), name="batch_review_rows"),
    path("rows/<int:row_id>/approve/", ApproveRowView.as_view(), name="approve_row"),
    path("rows/<int:row_id>/reject/", RejectRowView.as_view(), name="reject_row"),
]

