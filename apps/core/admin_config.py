from django.contrib.admin.apps import AdminConfig


class FloraAdminConfig(AdminConfig):
    default_site = "apps.core.admin_site.FloraAdminSite"
