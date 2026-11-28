from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "ODSON ICE — Administration"
admin.site.site_title = "ODSON ICE"
admin.site.index_title = "Gestion des données"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("shop.urls")),
]

# Fichiers médias (photos produits). En production, servis par Django tant
# qu'aucun serveur dédié n'est configuré : suffisant pour un petit catalogue.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
if not settings.DEBUG:
    from django.urls import re_path
    from django.views.static import serve

    urlpatterns += [
        re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
