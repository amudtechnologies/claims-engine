from django.apps import AppConfig, apps


class CmsConfig(AppConfig):
    name = "cms"
    default_auto_field = "django.db.models.BigAutoField"
    verbose_name = "contenido editorial"

    def ready(self):
        # Summernote loads jQuery from a public CDN, into the admin's origin.
        # Serve the admin's own copy instead. Its settings can't do it: the
        # package overwrites `base_js`/`default_js` with its theme's.
        config = apps.get_app_config("django_summernote").config
        config["base_js"] = ()
        jquery = "admin/js/vendor/jquery/jquery.min.js"
        if jquery not in config["default_js"]:
            config["default_js"] = (jquery, *config["default_js"])
