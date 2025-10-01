from django.apps import AppConfig

"""
    Konfigurationsklasse für die Django-App 'friendlyfhir'.
    Diese Klasse wird beim Starten des Django-Projekts 'hapifhir' verwendet
"""

class FriendlyfhirConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'friendlyfhir'
