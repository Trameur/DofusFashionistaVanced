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

"""Django settings for local development."""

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
    CONFIG_DIR = os.environ.get('FASHIONISTA_CONFIG_DIR', '/etc/fashionista')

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

# Import/export build sites (chardata/build_sites.py), prod only gets the agreed ones
BUILD_SITES_AGREED = ('dofusbook', 'dofus-stuffer', 'dofuscreator')
BUILD_SITES_ENABLED = (('dofusbook', 'dofus-stuffer', 'dofuscreator', 'dofusdb')
                       if DEBUG else BUILD_SITES_AGREED)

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
            'debug': True,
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
    'django.middleware.gzip.GZipMiddleware',
    'chardata.html_minify.HtmlMinifyMiddleware',
    # Report-only CSP, blocks nothing
    'chardata.csp.ContentSecurityPolicyReportOnlyMiddleware',
    'chardata.middleware.GameVersionMiddleware',
    'chardata.middleware.PageHitMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'chardata.url_language.PrefixOptionalLocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'chardata.middleware.EndedSessionMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'social_django.middleware.SocialAuthExceptionMiddleware',
    'chardata.html_minify.MarkRequestMiddleware',
]

# Uncomment to minify even in DEBUG mode.
# HTML_MINIFY = True

ROOT_URLCONF = 'fashionsite.urls'

WSGI_APPLICATION = 'fashionsite.wsgi.application'

LOGIN_REDIRECT_URL = '/'
LOGIN_URL = '/login/'

SOCIAL_AUTH_GOOGLE_OAUTH2_KEY = GEN_CONFIGS['SOCIAL_AUTH_GOOGLE_OAUTH2_KEY']
SOCIAL_AUTH_GOOGLE_OAUTH2_SECRET = GEN_CONFIGS['SOCIAL_AUTH_GOOGLE_OAUTH2_SECRET']
GOOGLE_OAUTH2_AUTH_EXTRA_ARGUMENTS = {'access_type':'offline'}
SOCIAL_AUTH_SESSION_EXPIRATION = False

if not DEBUG:
    SOCIAL_AUTH_REDIRECT_IS_HTTPS = True


USE_MYSQL = False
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
    if not serve_static or not DEBUG:
        #STATIC_URL = 'https://fashionistavanced.s3.eu-north-1.amazonaws.com/'
        #ALLOWED_HOSTS = ['fashionistavanced.com', 'www.fashionistavanced.com']
        STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
        STATIC_URL = '/static/'
    else:
        STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')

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
            'include_html': True,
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
        # Each DisallowedHost message differs, the mail filter can't dedupe them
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
    # Catch-all
    'root': {
        'handlers': ['console', 'mail_admins'],
        'level': 'ERROR',
    },
}

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'fashionista-cache',
    },
    'best_turn': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'fashionista-best-turn',
        'OPTIONS': {'MAX_ENTRIES': 5000},
    },
}


EMAIL_USE_TLS = GEN_CONFIGS['EMAIL_USE_TLS']
EMAIL_HOST = GEN_CONFIGS['EMAIL_HOST']
EMAIL_HOST_USER = GEN_CONFIGS['EMAIL_HOST_USER']
EMAIL_HOST_PASSWORD = GEN_CONFIGS['EMAIL_HOST_PASSWORD']
EMAIL_PORT = GEN_CONFIGS['EMAIL_PORT']

# FASHIONISTA_EMAIL_CONSOLE=1 prints outgoing mail to the terminal.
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

EXPERIMENTS = {
    'COMPARE_SETS': True,
    'TRANSLATION': True,
    'WEAPONS': True,
    'ITEM_LINKS': True,
    # FASHIONISTA_WAKFU=0 hides the Wakfu pages
    'WAKFU': os.environ.get('FASHIONISTA_WAKFU', '1') == '1',
}

DEFAULT_THEME = 'auto'

# Donation buttons shown on the /support/ page (a list of {'label', 'url'}).
SUPPORT_LINKS = [
    {'label': 'Ko-fi', 'url': 'https://ko-fi.com/dofusfashionista'},
]

# Ko-fi webhook: no token, no endpoint. A donation in another currency waits for a manual count.
KOFI_WEBHOOK_TOKEN = os.environ.get('KOFI_WEBHOOK_TOKEN', '').strip()
KOFI_COFFEE_PRICE = os.environ.get('KOFI_COFFEE_PRICE', '') or '3'
KOFI_CURRENCY = os.environ.get('KOFI_CURRENCY', '') or 'EUR'


# --- dev-only overrides ---

# No error mails locally, FASHIONISTA_MAIL_ERRORS=1 to test them
if os.environ.get('FASHIONISTA_MAIL_ERRORS') != '1':
    ADMINS = []

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

DATABASES['default']['NAME'] = '/tmp/fashionista_dev.sqlite3'
