# Copyright (C) 2020 The Dofus Fashionista
# 
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
# 
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
# 
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

"""Django settings for the site."""

# Build paths inside the project like this: os.path.join(BASE_DIR, ...)
import os
import json
import platform
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fashionista_version import (FASHIONISTA_VERSION, FASHIONISTA_BETA_VERSION,
                                 FASHIONISTA_DOFUS2_VERSION, FASHIONISTA_RETRO_VERSION,
                                 FASHIONISTA_TOUCH_VERSION, FASHIONISTA_TOUCHBETA_VERSION,
                                 FASHIONISTA_RETROBETA_VERSION)
BASE_DIR = os.path.dirname(os.path.dirname(__file__))

# Define the paths for Linux and Windows
if platform.system() == 'Windows':
    CONFIG_DIR = os.path.join(os.environ['APPDATA'], 'fashionista')
else:
    CONFIG_DIR = '/etc/fashionista'

CONFIG_DIR = os.environ.get('FASHIONISTA_CONFIG_DIR', CONFIG_DIR)

# Use the appropriate paths for the current platform
with open(os.path.join(CONFIG_DIR, 'gen_config.json'), 'r') as f:
    GEN_CONFIGS = json.loads(f.read())
    
# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = GEN_CONFIGS['SECRET_KEY']

# SECURITY WARNING: don't run with debug turned on in production!
with open(os.path.join(CONFIG_DIR, 'debug_mode')) as f:
    content = f.read().strip()
    DEBUG = (content == 'True')
    print('DEBUG: %s' % DEBUG)

# Build sites whose creators agreed (chardata/build_sites.py); DEBUG enables all
BUILD_SITES_AGREED = ('dofusbook', 'dofus-stuffer', 'dofuscreator')
BUILD_SITES_ENABLED = (('dofusbook', 'dofus-stuffer', 'dofuscreator', 'dofusdb')
                       if DEBUG else BUILD_SITES_AGREED)

# Off: import attempts are still written for the counters, without what was pasted
IMPORT_CAPTURE_CONTENT = True

# Screenshots sent with imports, whole site, over the last 24 hours
IMPORT_SHOTS_PER_DAY = 200
IMPORT_SHOT_BYTES_PER_DAY = 40 * 1024 * 1024

if DEBUG:
    ALLOWED_HOSTS = ["*"]
else:
    ALLOWED_HOSTS = [
        '.fashionistavanced.com',
        'fashionistavanced.com',
        '.dofusfashionista.gg',
        'dofusfashionista.gg',
        '178.105.48.220',
        '16.171.215.36',
        'localhost',
        '127.0.0.1',
        '[::1]',
    ]

# CSRF trusted origins for Django 4.0+
CSRF_TRUSTED_ORIGINS = [
    'https://fashionistavanced.com',
    'https://dofus.fashionistavanced.com',
    'https://www.fashionistavanced.com',
    'https://dofusfashionista.gg',
    'https://www.dofusfashionista.gg',
]

# Security settings for production (HTTPS)
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    CSRF_COOKIE_SAMESITE = 'Lax'
    SECURE_SSL_REDIRECT = False  # AWS/CloudFront handles redirect
    SECURE_HSTS_SECONDS = 31536000  # 1 year
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

# Proxies of ours that append to X-Forwarded-For, a load balancer being one; 0 reads CF-Connecting-IP, then X-Real-IP
CLIENT_ADDRESS_PROXY_HOPS = int(os.environ.get('CLIENT_ADDRESS_PROXY_HOPS', '0'))

STATIC_URL = '/static/'

STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')

# Raw skin and bone bundles from Ankama's CDN, and where the preview bakes them.
CHARACTER_BUNDLE_DIR = os.environ.get(
    'CHARACTER_BUNDLE_DIR',
    os.path.join(os.path.dirname(BASE_DIR), 'character_bundles'))
CHARACTER_CACHE_DIR = os.environ.get(
    'CHARACTER_CACHE_DIR', os.path.join(os.path.dirname(BASE_DIR), 'character_cache'))

# Application definition

INSTALLED_APPS = (
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'social_django',
    'static_s3',
    'chardata',
    'sslserver',
)


TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [
            # insert your TEMPLATE_DIRS here
        ],
        'APP_DIRS': True,
        'OPTIONS': {
            'debug': DEBUG,
            'context_processors': [
                # Insert your TEMPLATE_CONTEXT_PROCESSORS here or use this
                # list if you haven't customized them:
                'django.contrib.auth.context_processors.auth',
                'django.template.context_processors.debug',
                'django.template.context_processors.i18n',
                'django.template.context_processors.media',
                'django.template.context_processors.static',
                'django.template.context_processors.tz',
                'django.contrib.messages.context_processors.messages',
                'social_django.context_processors.backends',
                'social_django.context_processors.login_redirect',
                'django.template.context_processors.request',
                'fashionsite.context_processors.site_version',
                'chardata.context_processors.game_version',
                'chardata.context_processors.site_stats',
                'chardata.context_processors.ads',
                'chardata.context_processors.changelog',
                'chardata.context_processors.build_sites',
            ],
        },
    },
]

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTHENTICATION_BACKENDS = (
   'social_core.backends.google.GoogleOAuth2',
   'django.contrib.auth.backends.ModelBackend',
)

MIDDLEWARE = [
    # First on purpose: it wraps every other layer, LocaleMiddleware included,
    # so a request that picks its language from the URL cannot leave that
    # language active for whatever runs next on the same thread.
    'chardata.url_language.RestoreLanguageMiddleware',
    # Emits the SECURE_* headers configured above (hsts, nosniff, referrer-policy).
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.gzip.GZipMiddleware',
    'chardata.html_minify.HtmlMinifyMiddleware',
    # Report-only CSP: blocks nothing, makes the browser report what a policy would refuse
    'chardata.csp.ContentSecurityPolicyReportOnlyMiddleware',
    'chardata.middleware.GameVersionMiddleware',
    'chardata.middleware.PageHitMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    # Ours: Django would otherwise force the default language on every
    # url without a prefix, which turned the whole site English.
    'chardata.url_language.PrefixOptionalLocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'chardata.middleware.EndedSessionMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'chardata.middleware.PrivateForSignedInMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'chardata.SocialAuthExceptionMiddleware.SocialAuthExceptionMiddleware',
    'chardata.html_minify.MarkRequestMiddleware',
    # Last on purpose: every layer above treats its page as any other page
    'chardata.middleware.BareAnswerMiddleware',
]

# Uncomment to minify even in DEBUG mode.
# HTML_MINIFY = True

ROOT_URLCONF = 'fashionsite.urls'

WSGI_APPLICATION = 'fashionsite.wsgi.application'

LOGIN_REDIRECT_URL = '/'
LOGIN_URL = '/login/'
CSRF_FAILURE_VIEW = 'chardata.expired_page_view.expired_page'

SOCIAL_AUTH_GOOGLE_OAUTH2_KEY = GEN_CONFIGS['SOCIAL_AUTH_GOOGLE_OAUTH2_KEY']
SOCIAL_AUTH_GOOGLE_OAUTH2_SECRET = GEN_CONFIGS['SOCIAL_AUTH_GOOGLE_OAUTH2_SECRET']
GOOGLE_OAUTH2_AUTH_EXTRA_ARGUMENTS = {'access_type':'offline'}
SOCIAL_AUTH_SESSION_EXPIRATION = False

if not DEBUG:
    SOCIAL_AUTH_REDIRECT_IS_HTTPS = True


TEST_RUNNER = 'fashionsite.test_runner.ResetGameVersionRunner'


USE_MYSQL = True
if USE_MYSQL:
    # Docker support through environment variables
    DB_HOST = os.environ.get('DB_HOST', 'localhost')
    DB_PORT = os.environ.get('DB_PORT', '3306')
    DB_NAME = os.environ.get('DB_NAME', 'fashionista')
    DB_USER = os.environ.get('DB_USER', GEN_CONFIGS['mysql_USER'])
    DB_PASSWORD = os.environ.get('DB_PASSWORD', GEN_CONFIGS['mysql_PASSWORD'])
    
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.mysql', 
            'NAME': DB_NAME,
            'USER': DB_USER,
            'PASSWORD': DB_PASSWORD,
            'HOST': DB_HOST,
            'PORT': DB_PORT,
            'CONN_MAX_AGE': 60,
            'CONN_HEALTH_CHECKS': True,
            'OPTIONS': {
                'charset': 'utf8mb4',
                'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': os.path.join(BASE_DIR, 'db.sqlite3'),
        }
    }

# Internationalization
# https://docs.djangoproject.com/en/1.6/topics/i18n/

LANGUAGE_CODE = 'en'

LANGUAGES = (
    ('en', 'English'),
    ('fr', 'French'),
    ('es', 'Spanish'),
    ('pt', 'Portuguese'),
    ('de', 'Deutsch'),
)

LOCALE_PATHS = (os.path.join(os.path.dirname(os.path.abspath(__file__)), '../locale'),)

TIME_ZONE = 'UTC'

USE_I18N = True

USE_L10N = True

USE_TZ = True

DEFAULT_CHARSET = 'utf-8'


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/1.6/howto/static-files/

STATIC_FILES_BUCKET = 'fashionistavanced'
with open(os.path.join(CONFIG_DIR, 'serve_static')) as f:
    serve_static = True #f.read().startswith('True')
    #STATIC_URL = 'https://fashionistavanced.s3.eu-north-1.amazonaws.com/'
    #ALLOWED_HOSTS = ['fashionistavanced.com', 'www.fashionistavanced.com']
    STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
    STATIC_URL = '/static/'
    # Django 6 honours STORAGES and silently ignores the legacy STATICFILES_STORAGE.
    # ManifestStaticFilesStorage.url() needs a manifest, which runserver never collects.
    if not serve_static or not DEBUG:
        # A missing manifest entry degrades to the unhashed path instead of raising.
        _staticfiles_backend = 'fashionsite.storage.LenientManifestStaticFilesStorage'
    else:
        _staticfiles_backend = 'django.contrib.staticfiles.storage.StaticFilesStorage'
    STORAGES = {
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {'BACKEND': _staticfiles_backend},
    }

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'standard': {
            'format' : "[%(asctime)s] %(levelname)s [%(name)s:%(lineno)s] %(message)s",
            'datefmt' : "%d/%b/%Y %H:%M:%S"
        },
    },
    'filters': {
        'rate_limited_errors': {
            '()': 'chardata.log_filters.RateLimitedErrorFilter',
        },
    },
    'handlers': {
        'null': {
            'level':'DEBUG',
            'class':'logging.NullHandler',
        },
        #'logfile': {
        #    'level':'DEBUG',
        #    'class':'logging.handlers.RotatingFileHandler',
        #    'filename': '/tmp/fashionista_log.txt',
        #    'maxBytes': 50000,
        #    'backupCount': 2,
        #    'formatter': 'standard',
        #},
        'console':{
            'level':'INFO',
            'class':'logging.StreamHandler',
            'formatter': 'standard'
        },
        'mail_admins': {
            'level': 'ERROR',
            'class': 'django.utils.log.AdminEmailHandler',
            'filters': ['rate_limited_errors'],
            'include_html': False,
        },
    },
    'loggers': {
        'django': {
            'handlers':['console'],
            'propagate': True,
            'level':'WARN',
        },
        'django.request': {
            'handlers': ['console', 'mail_admins'],
            'level': 'ERROR',
            'propagate': False,
        },
        'django.security': {
            'handlers': ['console', 'mail_admins'],
            'level': 'ERROR',
            'propagate': False,
        },
        # Bots probe the raw IP with garbage Host headers; each DisallowedHost is
        # worded differently and slips past the rate-limited mail filter.
        'django.security.DisallowedHost': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
        'django.db.backends': {
            'handlers': ['console'],
            'level': 'DEBUG',
            'propagate': False,
        },
        # Browser reports are warnings, below the level of the root logger
        'chardata.csp_report_view': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
        # Anyone can post to the webhook: its refusals are logged, never mailed
        'chardata.kofi': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
        'MYAPP': {
            'handlers': ['console'],
            'level': 'DEBUG',
        },
    },
    # Catch-all. django.request and django.security set propagate=False, so
    # unhandled 500s are not mailed twice.
    'root': {
        'handlers': ['console', 'mail_admins'],
        'level': 'ERROR',
    },
}

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'fashionista-cache',
        # LocMemCache defaults to 300 entries and culls a third when it fills.
        # The shared-build meta alone can ask for more than that in one
        # request, so the six hour TTL was recomputing constantly.
        'OPTIONS': {'MAX_ENTRIES': 5000},
    },
    'best_turn': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'fashionista-best-turn',
        'OPTIONS': {'MAX_ENTRIES': 5000},
    },
    # Files when a folder is set, so that every worker reads what one searched
    'fights': {
        'BACKEND': 'django.core.cache.backends.%s' % (
            'filebased.FileBasedCache' if os.environ.get('FIGHT_CACHE_DIR') else 'locmem.LocMemCache'),
        'LOCATION': os.environ.get('FIGHT_CACHE_DIR') or 'fashionista-fights',
        'OPTIONS': {'MAX_ENTRIES': 5000},
    },
}


EMAIL_USE_TLS = GEN_CONFIGS['EMAIL_USE_TLS']
EMAIL_HOST = GEN_CONFIGS['EMAIL_HOST']
EMAIL_HOST_USER = GEN_CONFIGS['EMAIL_HOST_USER']
EMAIL_HOST_PASSWORD = GEN_CONFIGS['EMAIL_HOST_PASSWORD']
EMAIL_PORT = GEN_CONFIGS['EMAIL_PORT']

if os.environ.get('FASHIONISTA_EMAIL_CONSOLE') == '1':
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

ADMINS = ['"DofusFashionista Errors" <%s>' % EMAIL_HOST_USER]
SERVER_EMAIL = EMAIL_HOST_USER
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER

SITE_VERSION = FASHIONISTA_VERSION
SITE_VERSION_BETA = FASHIONISTA_BETA_VERSION
# Item-data update shown in the footer, per browsable game version.
SITE_VERSIONS = {
    'dofus3': FASHIONISTA_VERSION,
    'beta': FASHIONISTA_BETA_VERSION,
    'dofus2': FASHIONISTA_DOFUS2_VERSION,
    'retro': FASHIONISTA_RETRO_VERSION,
    'touch': FASHIONISTA_TOUCH_VERSION,
    'touchbeta': FASHIONISTA_TOUCHBETA_VERSION,
    'retrobeta': FASHIONISTA_RETROBETA_VERSION,
}
# True: Touch Beta and Retro Beta are in the menus and lists only while their data is ahead of the live game
HIDE_CAUGHT_UP_BETAS = True

EXPERIMENTS = {
    'COMPARE_SETS': True,
    'TRANSLATION': True,
    'WEAPONS': True,
    'ITEM_LINKS': True,
    # FASHIONISTA_WAKFU=1 serves the Wakfu pages
    'WAKFU': os.environ.get('FASHIONISTA_WAKFU') == '1',
}

# The drawn character on a build page. Off while the art assembly is reworked;
# the class avatar stands in.
CHARACTER_PREVIEW = False

DEFAULT_THEME = 'auto'

# Donation buttons shown on the /support/ page (a list of {'label', 'url'}).
SUPPORT_LINKS = [
    {'label': 'Ko-fi', 'url': 'https://ko-fi.com/dofusfashionista'},
]

# Ko-fi webhook: no token, no endpoint. A donation in another currency waits for a manual count.
KOFI_WEBHOOK_TOKEN = os.environ.get('KOFI_WEBHOOK_TOKEN', '').strip()
KOFI_COFFEE_PRICE = os.environ.get('KOFI_COFFEE_PRICE', '') or '3'
KOFI_CURRENCY = os.environ.get('KOFI_CURRENCY', '') or 'EUR'


