from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from friendlyfhir.models import SavedQuery
from unittest.mock import patch, Mock # Für Mocks in Tests
import json

User = get_user_model()

class FunktionaleTests(TestCase):

    def setUp(self):
        self.client = Client() # django-Testclient
        self.username = "pat"  # Testbenutzername
        self.password = "testpass123" #testpasswoort
        self.user = User.objects.create_user(username=self.username, password=self.password)
        self.fhir_url = "http://example.com/fhir"   # Test-FHIR-Server URL.
        self.login_url = reverse('login')     #URL für Login-seite
        self.welcome_url = reverse('welcome')    #URL für willkommenseite

    @patch('friendlyfhir.views.requests.get')
    def test_login_erfolgreich(self, mock_get):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        # Login-Request senden

        response = self.client.post(self.login_url, {
            "username": self.username,
            "password": self.password,
            "fhir_url": self.fhir_url
        })
         #wird überprüft,ob Statuscode 302 (Weiterleitung), Weiterleitung zur Willkommenseite, User in Session eingeloggt ist
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, self.welcome_url)
        self.assertTrue('_auth_user_id' in self.client.session)

    def test_seiten_erreichbar_nach_login(self):
        self.client.login(username=self.username, password=self.password)

        # Liste der zu testenden Seiten
        seiten = [
            reverse("welcome"),
            reverse("new_query"),
            reverse("saved_queries"),
            reverse("help"),
        ]
          # Für jede Seite wird es geprüft,ob Statuscode 200 (OK)
        for seite in seiten:
            response = self.client.get(seite)
            self.assertEqual(response.status_code, 200)

    def test_zuruecksetzen_button_existiert(self):
        # """wird gestestet ob der Zurücksetzen-Button voranden ist"""

        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("new_query"))
        self.assertContains(response, 'Zurücksetzen')

    def test_and_where_buttons_existieren(self):
        # wird gestestet ob WHERE,AND, OR Button  voranden ist

        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("new_query"))
        self.assertContains(response, 'WHERE')
        self.assertContains(response, 'AND')
        self.assertContains(response, 'OR')

    def test_kopieren_button_existiert(self):
       # wird gestestet ob der kopieren-Button voranden ist


        self.client.login(username=self.username, password=self.password)
        response = self.client.get(reverse("new_query"))
        self.assertContains(response, 'Kopieren')

    def test_detail_anzeigen_button_existiert(self):

        """wird gestestet ob der Detail anzeigen voranden ist"""

        self.client.login(username=self.username, password=self.password)
        #Testabfrage erstellen 
        query = SavedQuery.objects.create(
            user=self.user,
            server_url=self.fhir_url,
            name="Testabfrage",
            resource_type="Patient",
            full_url="http://example.com/fhir/Patient?_count=10"
        )
        #Testdaten in Session speichern.
        session = self.client.session
        session['fhir_results'] = """
        {
            "entry": [{
                "resource": {
                    "id": "123",
                    "name": [{"family": "Müller", "given": ["Max"]}],
                    "gender": "male",
                    "birthDate": "1990-01-01"
                }
            }]
        }
        """
        session.save()
        #Erbgebnisseite aufrufen und Prüfen

        response = self.client.get(reverse("ergebnisseite"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Detail anzeigen')

    def test_query_speichern_und_loeschen(self):
        self.client.login(username=self.username, password=self.password)
        #Testdaten für Abfrage
        payload = {
            "server_url": self.fhir_url,
            "resource_type": "Patient",
            "full_url": f"{self.fhir_url}/Patient?name=Müller",
            "query_parameters": {"name": "Müller"},
            "name": "Testabfrage"
        }

        # Abfrage  Speichern
        response = self.client.post(
            reverse("save_query"),
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        query_id = response.json().get("id")
        self.assertTrue(SavedQuery.objects.filter(id=query_id).exists())

        # Abfrage Löschen
        response = self.client.post(reverse("delete_query", args=[query_id]))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(SavedQuery.objects.filter(id=query_id).exists())

    def test_run_saved_query(self):
        self.client.login(username=self.username, password=self.password)

        #Abfragen erstellen

        query = SavedQuery.objects.create(
            user=self.user,
            server_url=self.fhir_url,
            name="Demo",
            resource_type="Patient",
            full_url="http://example.com/fhir/Patient?name=Test"
        )
        #Abfrage ausführen

        response = self.client.post(reverse("run_saved_query", args=[query.id]))
        self.assertEqual(response.status_code, 200)
        self.assertIn("redirect_url", response.json())
        self.assertIn("restore_query", self.client.session)

