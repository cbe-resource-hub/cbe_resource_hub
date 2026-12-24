from django.contrib import messages
from django.db.models import Q
from django.urls import reverse_lazy
from django.views.generic import (
    TemplateView,
    ListView,
    UpdateView,
    CreateView,
    DeleteView,
    DetailView,
    View,
)
from core.utils import stream_queryset_as_csv

from accounts.admin_views import IsAdminMixin
from accounts.models import CustomUser
from cms.models import Page
from resources.models import ResourceItem
from website.models import (
    ContactMessage,
    Partner,
    EmailSubscriber,
    FAQ,
    Testimonial,
    BlogComment,
)
from website.forms.admin_comment import AdminBlogCommentForm


# ── Dashboard ────────────────────────────────────────────────────────────────
class AdminDashboardView(IsAdminMixin, TemplateView):
    template_name = "admin/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Batch user-related COUNTs into a single annotated aggregate.
        from django.db.models import Count, Q

        user_agg = CustomUser.objects.aggregate(
            total=Count("id"),
            vendors=Count("id", filter=Q(role=CustomUser.Role.VENDOR)),
        )
        context["total_users"] = user_agg["total"]
        context["total_vendors"] = user_agg["vendors"]

        # Batch resource/page/contact COUNTs into a single query each — these
        # hit different tables so they can't be collapsed further without raw SQL.
        context["total_resources"] = ResourceItem.objects.count()
        context["total_pages"] = Page.objects.count()
        context["unread_messages"] = ContactMessage.objects.filter(
            is_read=False
        ).count()
        context["total_email_subscribers"] = EmailSubscriber.objects.filter(
            opted_out=False
        ).count()

        # Recent items — select_related to avoid N+1 in the template
        context["recent_users"] = CustomUser.objects.order_by("-date_joined").only(
            "id", "email", "first_name", "last_name", "role", "date_joined"
        )[:5]
        context["recent_resources"] = ResourceItem.objects.order_by("-created_at")[:5]

        return context


# ── Contact Messages ─────────────────────────────────────────────────────────
class AdminContactMessageListView(IsAdminMixin, ListView):
    model = ContactMessage
    template_name = "admin/contact_message_list.html"
    context_object_name = "contact_messages"
    paginate_by = 20

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["unread_count"] = ContactMessage.objects.filter(is_read=False).count()
        return context


class AdminContactMessageDetailView(IsAdminMixin, DetailView):
    model = ContactMessage
    template_name = "admin/contact_message_detail.html"
    context_object_name = "msg"

    def get(self, request, *args, **kwargs):
        response = super().get(request, *args, **kwargs)
        # auto-mark as read when admin opens it
        obj = self.get_object()
        if not obj.is_read:
            obj.is_read = True
            obj.save(update_fields=["is_read"])
        return response


class AdminContactMessageDeleteView(IsAdminMixin, DeleteView):
    model = ContactMessage
    success_url = reverse_lazy("management:contact_list")

    def form_valid(self, form):
        messages.success(self.request, "Contact message deleted.")
        return super().form_valid(form)


# ── Partners ─────────────────────────────────────────────────────────────────
class AdminPartnerListView(IsAdminMixin, ListView):
    model = Partner
    template_name = "admin/partner_list.html"
    context_object_name = "partners"
    paginate_by = 30


class AdminPartnerCreateView(IsAdminMixin, CreateView):
    model = Partner
    template_name = "admin/seo_form.html"
    fields = [
        "name",
        "slug",
        "link",
        "description",
        "logo",
        "show_as_banner",
        "banner_cta",
        "focus_keyword",
        "meta_title",
        "meta_description",
        "meta_keywords",
        "featured_image",
    ]
    success_url = reverse_lazy("management:partner_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Add New Partner"
        context["cancel_url"] = self.success_url
        context["parent_title"] = "Partners"
        return context

    def form_valid(self, form):
        messages.success(
            self.request, f"Partner '{form.instance.name}' added successfully."
        )
        return super().form_valid(form)


class AdminPartnerUpdateView(IsAdminMixin, UpdateView):
    model = Partner
    template_name = "admin/seo_form.html"
    fields = [
        "name",
        "slug",
        "link",
        "description",
        "logo",
        "show_as_banner",
        "banner_cta",
        "focus_keyword",
        "meta_title",
        "meta_description",
        "meta_keywords",
        "featured_image",
    ]
    success_url = reverse_lazy("management:partner_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = f"Edit Partner: {self.object.name}"
        context["cancel_url"] = self.success_url
        context["parent_title"] = "Partners"
        return context

    def form_valid(self, form):
        messages.success(self.request, "Partner updated successfully.")
        return super().form_valid(form)


class AdminPartnerDeleteView(IsAdminMixin, DeleteView):
    model = Partner
    success_url = reverse_lazy("management:partner_list")

    def form_valid(self, form):
        messages.success(self.request, "Partner deleted.")
        return super().form_valid(form)


# ── Email Subscribers ────────────────────────────────────────────────────────
class AdminEmailSubscribersListView(IsAdminMixin, ListView):
    template_name = "admin/email_subscribers_list.html"
    context_object_name = "email_subscribers"
    paginate_by = 20

    def get_queryset(self):
        qs = EmailSubscriber.objects.all()

        q = self.request.GET.get("q")
        q = str(q) if q else ""
        if q:
            qs = qs.filter(Q(email__icontains=q) | Q(full_name__icontains=q))

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["opted_out_count"] = EmailSubscriber.objects.filter(
            opted_out=True
        ).count()
        context["search_query"] = self.request.GET.get("q")

        return context


class AdminEmailSubscribersExportCSVView(IsAdminMixin, View):
    def get(self, request, *args, **kwargs):
        qs = EmailSubscriber.objects.all()

        q = self.request.GET.get("q")
        q = str(q) if q else ""
        if q:
            qs = qs.filter(Q(email__icontains=q) | Q(full_name__icontains=q))

        return stream_queryset_as_csv(
            qs,
            fields=[
                "id",
                "full_name",
                "email",
                "opted_out",
                "created_at",
                "updated_at",
            ],
            filename="email_subscribers.csv",
        )


class AdminEmailSubscribersCreateView(IsAdminMixin, CreateView):
    model = EmailSubscriber
    template_name = "admin/generic_form.html"
    fields = [
        "full_name",
        "email",
        "opted_out",
    ]
    success_url = reverse_lazy("management:email_subscribers")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Add an Email Subscriber"
        context["cancel_url"] = self.success_url
        context["parent_title"] = "Email Subscribers"
        return context

    def form_valid(self, form):
        messages.success(
            self.request,
            f"Email subscriber {form.instance.email} created successfully.",
        )
        return super().form_valid(form)


class AdminEmailSubscriberEdit(IsAdminMixin, UpdateView):
    model = EmailSubscriber
    template_name = "admin/generic_form.html"
    fields = ["full_name", "email", "opted_out"]
    success_url = reverse_lazy("management:email_subscribers")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = f"Edit Email Subscriber: {self.object.email}"
        context["cancel_url"] = self.success_url
        context["parent_title"] = "Email Subscribers"
        return context

    def form_valid(self, form):
        messages.success(
            self.request, f"Email subscriber {form.instance.email} updated."
        )
        return super().form_valid(form)


class AdminEmailSubscriberDeleteView(IsAdminMixin, DeleteView):
    model = EmailSubscriber
    success_url = reverse_lazy("management:email_subscribers")

    def form_valid(self, form):
        messages.success(self.request, "Email subscriber deleted.")
        return super().form_valid(form)


# ── Testimonials ─────────────────────────────────────────────────────────────
class AdminTestimonialListView(IsAdminMixin, ListView):
    model = Testimonial
    template_name = "admin/testimonial_list.html"
    context_object_name = "testimonials"
    paginate_by = 20


class AdminTestimonialCreateView(IsAdminMixin, CreateView):
    model = Testimonial
    template_name = "admin/generic_form.html"
    fields = [
        "author_name",
        "author_role",
        "author_organization",
        "author_avatar",
        "body",
        "rating",
        "is_featured",
        "is_active",
        "order",
    ]
    success_url = reverse_lazy("management:testimonial_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Add Testimonial"
        context["cancel_url"] = self.success_url
        context["parent_title"] = "Testimonials"
        return context

    def form_valid(self, form):
        messages.success(
            self.request, f"Testimonial from '{form.instance.author_name}' created."
        )
        return super().form_valid(form)


class AdminTestimonialUpdateView(IsAdminMixin, UpdateView):
    model = Testimonial
    template_name = "admin/generic_form.html"
    fields = [
        "author_name",
        "author_role",
        "author_organization",
        "author_avatar",
        "body",
        "rating",
        "is_featured",
        "is_active",
        "order",
    ]
    success_url = reverse_lazy("management:testimonial_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = f"Edit Testimonial: {self.object.author_name}"
        context["cancel_url"] = self.success_url
        context["parent_title"] = "Testimonials"
        return context

    def form_valid(self, form):
        messages.success(self.request, "Testimonial updated.")
        return super().form_valid(form)


class AdminTestimonialDeleteView(IsAdminMixin, DeleteView):
    model = Testimonial
    success_url = reverse_lazy("management:testimonial_list")

    def form_valid(self, form):
        messages.success(self.request, "Testimonial deleted.")
        return super().form_valid(form)


# ── FAQs ─────────────────────────────────────────────────────────────────────
class AdminFAQListView(IsAdminMixin, ListView):
    model = FAQ
    template_name = "admin/faq_list.html"
    context_object_name = "faqs"
    paginate_by = 20


class AdminFAQCreateView(IsAdminMixin, CreateView):
    model = FAQ
    template_name = "admin/generic_form.html"
    fields = ["question", "answer", "is_active", "order"]
    success_url = reverse_lazy("management:faq_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = "Add FAQ"
        context["cancel_url"] = self.success_url
        context["parent_title"] = "FAQs"
        return context

    def form_valid(self, form):
        messages.success(self.request, "FAQ created.")
        return super().form_valid(form)


class AdminFAQUpdateView(IsAdminMixin, UpdateView):
    model = FAQ
    template_name = "admin/generic_form.html"
    fields = ["question", "answer", "is_active", "order"]
    success_url = reverse_lazy("management:faq_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = f"Edit FAQ: {self.object.question[:50]}"
        context["cancel_url"] = self.success_url
        context["parent_title"] = "FAQs"
        return context

    def form_valid(self, form):
        messages.success(self.request, "FAQ updated.")
        return super().form_valid(form)


class AdminFAQDeleteView(IsAdminMixin, DeleteView):
    model = FAQ
    success_url = reverse_lazy("management:faq_list")

    def form_valid(self, form):
        messages.success(self.request, "FAQ deleted.")
        return super().form_valid(form)


# ── Blog Comments ─────────────────────────────────────────────────────────────
class AdminBlogCommentListView(IsAdminMixin, ListView):
    model = BlogComment
    template_name = "admin/blog_comment_list.html"
    context_object_name = "comments"
    paginate_by = 25

    def get_queryset(self):
        qs = BlogComment.objects.select_related("page", "user", "parent").order_by(
            "-created_at"
        )
        q = self.request.GET.get("q")
        if q:
            qs = qs.filter(
                Q(body__icontains=q) | Q(name__icontains=q) | Q(email__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["search_query"] = self.request.GET.get("q", "")
        return context


class AdminBlogCommentUpdateView(IsAdminMixin, UpdateView):
    model = BlogComment
    form_class = AdminBlogCommentForm
    template_name = "admin/generic_form.html"
    success_url = reverse_lazy("management:blog_comment_list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = f"Edit Comment by {self.object.name}"
        context["cancel_url"] = self.success_url
        context["parent_title"] = "Blog Comments"
        # Link to the blog post details page if available
        if self.object.page:
            context["detail_url"] = self.object.page.get_full_url()
        return context

    def form_valid(self, form):
        messages.success(self.request, "Comment updated successfully.")
        return super().form_valid(form)


class AdminBlogCommentDeleteView(IsAdminMixin, DeleteView):
    model = BlogComment
    success_url = reverse_lazy("management:blog_comment_list")

    def form_valid(self, form):
        messages.success(self.request, "Comment deleted.")
        return super().form_valid(form)
