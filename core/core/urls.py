"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.sitemaps.views import sitemap as sitemap_view
from django.views.decorators.cache import cache_page

from avto import seo, webapp
from django.contrib import admin
from django.urls import path, include, re_path

from avto.db_storage import serve as db_serve
from django.conf.urls.i18n import i18n_patterns

from avto.admin_profile import password_change, profile as admin_profile
from avto.group_views import leaderboard as admin_leaderboard
from avto.views import admin_activity, admin_login, admin_logout, set_site_language


from avto.lecture_views import lecture_asset
from avto.website_views import asset as website_asset

urlpatterns = [
    re_path(r"^files/(?P<name>db[pu]?/[a-f0-9]{32}\.[a-z0-9]{1,5})$", db_serve, name="stored_file"),
    path("website-assets/<str:name>/", website_asset, name="website_asset"),
    path("admin/website/", include("avto.website_urls")),
    path("lecture-assets/<str:name>/", lecture_asset, name="lecture_asset"),
    path('i18n/setlang/', set_site_language, name='set_language'),
    path('admin/students/', include('avto.student_urls')),
    path('admin/monitoring/', include('avto.monitoring_urls')),
    path('admin/teachers/', include('avto.teacher_urls')),
    path('admin/backup/', include('avto.backup_urls')),
    path('admin/security/', include('avto.security_urls')),
    path('robots.txt', seo.robots_txt, name='robots_txt'),
    path('manifest.webmanifest', webapp.manifest, name='webapp_manifest'),
    path('llms.txt', seo.llms_txt, name='llms_txt'),
    path('sitemap.xml', cache_page(60 * 60)(sitemap_view), {'sitemaps': seo.SITEMAPS}, name='sitemap'),
    path('admin/express/', include('avto.express_urls')),
    path('admin/assignments/', include('avto.assignment_urls')),
    path('admin/news/', include('avto.news_admin_urls')),
    path('admin/exam-dates/', include('avto.exam_date_admin')),
    path('admin/lectures/', include('avto.lecture_admin_urls')),
    path('admin/road-signs/', include('avto.road_sign_urls')),
    path('admin/questions/', include('avto.question_urls')),
    path('admin/groups/', include('avto.group_urls')),
    path('admin/leaderboard/', admin_leaderboard, name='admin_leaderboard'),
    path('admin/login/', admin_login),
    path('admin/logout/', admin_logout),
    path('admin/profile/', admin_profile, name='admin_profile'),
    path('admin/password_change/', password_change),
    path('admin/activity/', admin_activity, name='admin_activity'),
    path('admin/', admin.site.urls),
]

urlpatterns += i18n_patterns(
    path('', include('avto.urls')),
)

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    # No CDN/bucket yet: serve uploaded media (road-sign images) straight from the app.
    from avto.db_storage import serve_media

    urlpatterns += [
        re_path(r"^media/(?P<path>.*)$", serve_media),
    ]

handler404 = "avto.views.error"
