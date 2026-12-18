from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    # POST /i18n/setlang/ switches the interface language (EN / RU / KY).
    path("i18n/", include("django.conf.urls.i18n")),
    path("", include("users.urls")),
    path("", include("tracker.urls")),
]
