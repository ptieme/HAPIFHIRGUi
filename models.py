from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError
import uuid
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin

""" Modell zur Speicherung von FHIR-Abfragen """

class SavedQuery(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    ''' URL des FHIR-Servers, von dem die Abfrage stammt '''
    server_url = models.URLField(max_length=500, blank=True, null=True)

    ''' Optionaler benutzerdefinierter Name der Abfrage '''
    name = models.CharField(max_length=100, blank=True, null=True)
    
    ''' Ressourcentyp (z.B. Patient, Observation) '''
    resource_type = models.CharField(max_length=50)
    
    ''' vollständige URL der Abfrage inkl. Filterparameter '''
    full_url = models.TextField()
    
    ''' Zeitpunkt der Erstellung (automatisch gesetzt) '''
    created_at = models.DateTimeField(auto_now_add=True)
    
    ''' Abfrageparameter als JSON (Dictionary-Struktur) '''
    query_parameters = models.JSONField(default=dict)

    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.resource_type} query ({self.pk})"

    def clean(self):
        if not self.full_url.startswith(('http://', 'https://')):
            raise ValidationError("Die URL muss mit http oder https beginnen.")

        fhir_resources = [
            "Patient", "Observation", "Encounter", "DiagnosticReport", "Appointment",
            "AllergyIntolerance", "Condition", "Medication", "Practitioner", "Immunization"
        ]

        if not any(f"/{res}" in self.full_url for res in fhir_resources):
            raise ValidationError("Die URL scheint keine gültige FHIR-Ressource zu enthalten.")

class BenutzerManager(BaseUserManager):
    def create_user(self, username, password=None, **extra_fields):
        if not username:
            raise ValueError('Benutzername erforderlich')
        user = self.model(username=username, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user
    
    def create_superuser(self, username, password, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(username, password, **extra_fields)

class Benutzer(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = models.CharField(max_length=150, unique=True)
    register_at = models.DateTimeField(auto_now_add=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    USERNAME_FIELD = 'username'

    objects = BenutzerManager()
    
    def __str__(self):
        return self.username

class Lezeichen(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    server_url = models.URLField(max_length=500)
    resource_type = models.CharField(max_length=50)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.resource_type}"
