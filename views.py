import hashlib
from django.contrib.messages import get_messages
from django.http import HttpResponse
from django.core.paginator import Paginator
from django.shortcuts import render, redirect
from friendlyfhir .models import SavedQuery, Benutzer
from django.contrib.auth.models import User
from django.views.decorators.csrf import csrf_exempt
import json
from django.views.decorators.http import require_POST
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from urllib.parse import urlparse
import requests
from django.http import JsonResponse, HttpResponseBadRequest
from django.conf import settings
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth import logout
from django.contrib import messages
from django.core.validators import URLValidator
from django.core.exceptions import ValidationError
from requests.auth import HTTPBasicAuth
from django.contrib.auth import get_user_model
User = get_user_model()
from collections import defaultdict
from django.http import HttpResponseRedirect
from datetime import datetime
from django.conf import settings
import logging

logger = logging.getLogger(__name__)


""" Standard-Startseite """


@login_required
def welcome(request):
    return render(request, 'welcome.html', {'is_main_page': True})


""" Seite  zur Erstellung einer neuen FHIR-Abfrage """


@csrf_exempt
@login_required
def new_query(request):
    if request.method == "POST":
        fhir_url = request.POST.get("fhir_url", "").strip()
        if fhir_url and fhir_url.startswith("http"):
            request.session["fhir_server_url"] = fhir_url
            print("URL FHIR in session gespeichert:", fhir_url)
            return redirect("new_query")

    

    print(" URL in session:", request.session.get("fhir_server_url"))

    return render(request, 'query_form.html', {
        'is_welcome_page': False,
        'is_main_page': True,
        'hide_nav': False,
        'hide_footer': False,
        'fhir_url': request.session.get("fhir_server_url", "")
    })


""" Hier geht es um die Anzeige gespeicherte Abfrage """


@login_required
def gespeicherte_abfragen(request):

    if not request.user.is_authenticated:
        return redirect('login')

    queries = SavedQuery.objects.filter(
        user=request.user).order_by('-created_at')
    return render(request, 'gespeicherte-abfragen.html', {
        'gespeicherte_abfragen': queries,
        'is_welcome_page': False,
        'is_main_page': False,
        'hide_nav': False,
        'hide_footer': False
    })


""" Hier geht es um Hilfeseite der Anwendung """


@login_required
def hilfe(request):
    return render(request, 'hilfe.html', {
        'is_welcome_page': False,
        'is_main_page': False,
        'hide_nav': False,
        'hide_footer': False
    })


""" Hier wird eine FHIR-Abfrage(via POST, CSRF deaktiviert für API-Aufruf) """
@csrf_exempt
@require_http_methods(["POST"])
def save_query(request):
    try:
        data = json.loads(request.body)
        
        
        if not all(k in data for k in ['server_url', 'resource_type', 'full_url']):
            raise ValidationError("Fehlende Pflichtfelder")
        
        query = SavedQuery(
            user=request.user,
            name=data.get('name', f"Abfrage-{datetime.now().strftime('%Y%m%d-%H%M%S')}"),
            server_url=data['server_url'],
            resource_type=data['resource_type'],
            query_parameters=data.get('query_parameters', {}),
            full_url=data['full_url']
        )
        
        query.full_clean()  
        query.save()
        
        return JsonResponse({
            'status': 'success',
            'id': query.id
        })
        
    except ValidationError as e:
        return JsonResponse({
            'status': 'error',
            'message': 'Validierungsfehler',
            'errors': e.message_dict
        }, status=400)
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=500)
""" Hier geht es um das Löschen von einer gespeicherten Abfrage """
@require_http_methods(["POST"])
@login_required
def delete_query(request, query_id):
    try:
        query = SavedQuery.objects.get(id=query_id, user=request.user)
        query.delete()
        return JsonResponse({
            'status': 'success',
            'message': 'Erfolgreich gelöscht',
            'deleted_id': query_id
        })
    except SavedQuery.DoesNotExist:
        return JsonResponse({
            'status': 'error',
            'message': 'Abfrage existiert nicht oder keine Berechtigung'
        }, status=404)
    except Exception as e:
        logger.error(f"Delete error: {str(e)}")  
        return JsonResponse({
            'status': 'error',
            'message': 'Interner Serverfehler'
        }, status=500)
@login_required
@csrf_exempt
def fhir_proxy(request):

    fhir_url = request.GET.get('url')
    if not fhir_url:
        return HttpResponseBadRequest("Fhelende FHIR-URL")
    """ Sicherheitsprüfung """
    if any(bad.lower() in fhir_url.lower() for bad in settings.FHIR_PROXY_SETTINGS.get('BLACKLIST', [])):
        return HttpResponseBadRequest("Nicht autorisierte URL(gesperrt/auf Blacklist)")

    max_length = settings.FHIR_PROXY_SETTINGS.get('MAX_URL_LENGTH', 2000)
    if len(fhir_url) > max_length:
        return HttpResponseBadRequest(f"URL zu lang (max {max_length} charaktere)")
    """ Validierung der URL-Struktur und Pfadprüfung """
    try:
        parsed = urlparse(fhir_url)
        if not parsed.scheme or not parsed.netloc:
            return HttpResponseBadRequest("Ungültige URL")

        if not any(path in fhir_url for path in ['fhir', 'baseR4', 'api']):
            return HttpResponseBadRequest("Die URL scheint kein gültiger FHIR-Endpunkt zu sein")
    except:
        return HttpResponseBadRequest("Fehler beim Interpretieren der URL")

    """ FHIR-Header definieren """
    headers = {
        'Accept': 'application/fhir+json',
        'Content-Type': 'application/fhir+json',
        'User-Agent': 'FHIR-GUI/1.0'
    }
    # Authentifizierungsdaten aus der Session holen
    username = request.session.get('username')
    password = request.session.get('password')
    """ GET oder POST Anfrage an die Ziel-URL weiterleiten """
    try:
        if request.method == 'GET':
            resp = requests.get(
                fhir_url,
                headers=headers,
                timeout=5,  
                auth=HTTPBasicAuth(username, password)
            )
        elif request.method == 'POST':
            resp = requests.post(
                fhir_url,
                data=request.body,
                headers=headers,
                timeout=5,
                auth=HTTPBasicAuth(username, password)
            )
        else:
            return JsonResponse({'error': 'Nicht unterstützte Methode'}, status=400)

        return JsonResponse(resp.json(), status=resp.status_code)

    except requests.Timeout:
        return JsonResponse({'error': ' Zeitüberschreitung – Antwort dauert zu lange'}, status=504)

    except requests.RequestException as e:
        return JsonResponse({'error': f'Anfrage fehlgeschlagen: {str(e)}'}, status=500)


def login_view(request):
    if request.method == 'POST':
        username = request.POST.get("username")
        password = request.POST.get("password")
        fhir_url = request.POST.get("fhir_url")

        try:
            URLValidator()(fhir_url)
            if not fhir_url.startswith("http"):
                raise ValidationError("URL muss mit http/https beginnen.")
            if "fhir" not in fhir_url.lower():
                raise ValidationError("Kein FHIR-Endpunkt.")
        except ValidationError:
            messages.error(request, "Ungültige FHIR-URL.")
            return render(request, 'anmeldeseite.html')

        try:
            response = requests.get(
                fhir_url.rstrip("/") + "/Patient",
                auth=HTTPBasicAuth(username, password),
                headers={"Accept": "application/fhir+json"},
                timeout=10
            )
            print("→ GET Status:", response.status_code)
        except requests.exceptions.RequestException as e:
            print("Connection error:", str(e))
            messages.error(request, "Verbindungsfehler.")
            return render(request, 'anmeldeseite.html')

        if response.status_code == 200:
            user, created = User.objects.get_or_create(username=username)
            if created:
                user.set_password(password)
                user.save()

            login(request, user)

            request.session['fhir_url'] = fhir_url
            request.session['username'] = username
            request.session['password'] = password

            messages.success(request, "Erfolgreich verbunden.")
            return redirect('welcome')
        else:
            messages.error(request, "Ungültige Anmeldedaten.")
            return render(request, 'anmeldeseite.html')

    return render(request, 'anmeldeseite.html')


def logout_view(request):
    logout(request)
    request.session.flush()
    storage = get_messages(request)
    for _ in storage:
        pass

    messages.success(request, "Sie wurden erfolgreich abgemeldet")
    return redirect('login')  


@login_required
def fhir_gui(request):
    # Rendert eine Template-Seite, die deine FHIR GUI enthält
    return render(request, 'fhir_gui.html')

@login_required
@csrf_exempt
def ergebnisseite(request):
    restore_query = request.session.get('restore_query')
    if restore_query:
        del request.session['restore_query']  
        request.session['auto_query_url'] = restore_query['full_url']
    if request.method == "POST":
        raw_json = request.POST.get("raw_json")
        

        try:
                json_data = json.loads(raw_json)
        except (json.JSONDecodeError, TypeError):
                return render(request, "ergebnisse.html", {
                    "patients": [],
                    "json_data": "{}",
                    "result_count": 0,
                    "error": "Ungültiges JSON erhalten"
                })


        
        request.session['fhir_results'] = raw_json

        patients = []
        for entry in json_data.get("entry", []):
            res = entry.get("resource", {})
            patient_id = res.get("id")
            if not patient_id:
                continue  

            name_data = res.get("name", [{}])[0]
            patients.append({
                "id": patient_id,
                "family": name_data.get("family", "—"),
                "given": name_data.get("given", ["—"])[0] if name_data.get("given") else "—",
                "gender": res.get("gender", "—"),
                "birthDate": res.get("birthDate", "—")
            })

        paginator = Paginator(patients, 10)  
        page_number = request.GET.get("page", 1)
        page_obj = paginator.get_page(page_number)

        return render(request, "ergebnisse.html", {
            "patients": page_obj,
            "json_data": json.dumps(json_data, indent=2),
            "result_count": len(patients)
        })

    
    raw_json = request.session.get("fhir_results")
    
    query_data = request.session.get("restore_query")
    if query_data:
        try:
            response = requests.get(query_data['url'], headers={"Accept": "application/fhir+json"}, timeout=5)
            if response.status_code == 200:
                raw_json = response.text
                request.session['fhir_results'] = raw_json  
            else:
                messages.error(request, f"Fehler vom FHIR-Server: {response.status_code}")
                return redirect('saved_queries')
        except Exception as e:
            messages.error(request, f"Verbindungsfehler: {str(e)}")
            return redirect('saved_queries')

    if not raw_json:
        return redirect("new_query")

    json_data = json.loads(raw_json)
    patients = []
    for entry in json_data.get("entry", []):
        res = entry.get("resource", {})
        patient_id = res.get("id")
        if not patient_id:
            continue  

        name_data = res.get("name", [{}])[0]
        patients.append({
            "id": patient_id,
            "family": name_data.get("family", "—"),
            "given": name_data.get("given", ["—"])[0] if name_data.get("given") else "—",
            "gender": res.get("gender", "—"),
            "birthDate": res.get("birthDate", "—")
        })

    paginator = Paginator(patients, 10)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    return render(request, "ergebnisse.html", {
        "patients": page_obj,
        "json_data": json.dumps(json_data, indent=2),
        "result_count":len(patients)
    })

@login_required

@login_required
def patient_detail(request, patient_id):
    base_url = request.session.get("fhir_url")
    auth = HTTPBasicAuth(request.session.get("username"), request.session.get("password"))

    if not base_url:
        return HttpResponse(" Serveur FHIR nicht konfiguriert", status=400)

    def fetch_fhir_data(url_suffix, params=None):
        url = f"{base_url.rstrip('/')}/{url_suffix}"
        try:
            response = requests.get(
                url,
                headers={"Accept": "application/fhir+json"},
                auth=auth,
                params=params,
                timeout=10
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f" Erreur FHIR ({url_suffix}):", e)
            return None

    
    patient_data = fetch_fhir_data(f"Patient/{patient_id}")
    if not patient_data:
        return HttpResponse("Patient nicht gefunden", status=404)

    patient_info = {
        'id': patient_data.get('id'),
        'name': ' '.join(patient_data.get('name', [{}])[0].get('given', [])) + ' ' + patient_data.get('name', [{}])[0].get('family', ''),
        'family': patient_data.get('name', [{}])[0].get('family', '—'),
        'given': ' '.join(patient_data.get('name', [{}])[0].get('given', ['—'])),
        'gender': patient_data.get('gender', '—'),
        'birthDate': patient_data.get('birthDate', '—'),
        'telecom': patient_data.get('telecom', []),
        'address': patient_data.get('address', [{}])[0]
    }

    
    seen_resources = set()
    

    def is_unique(resource):
        if not resource:
            return False
        key = f"{resource.get('resourceType')}/{resource.get('id')}"
        if key in seen_resources:
            return False
        seen_resources.add(key)
        return True

    
    grouped_resources = defaultdict(list)
    everything_data = fetch_fhir_data(f"Patient/{patient_id}/$everything")

    if everything_data and 'entry' in everything_data:
        for entry in everything_data['entry']:
            resource = entry.get('resource', {})
            if is_unique(resource):
                res_type = resource.get('resourceType')
                grouped_resources[res_type].append(resource)
    else:
        resource_types = ['Observation', 'Condition', 'MedicationRequest', 'Encounter', 'Procedure']
        for res_type in resource_types:
            bundle = fetch_fhir_data(res_type, {'patient': patient_id})
            if bundle and 'entry' in bundle:
                for entry in bundle['entry']:
                    resource = entry.get('resource', {})
                    if is_unique(resource):
                        grouped_resources[res_type].append(resource)

    # Debug
    print("=== ECHTER INHALT ===")
    for i, (res_type, items) in enumerate(grouped_resources.items(), 1):
        print(f"{res_type}: {len(items)} ressource(s)")

    return render(request, 'patient_detail.html', context={
        'patient': patient_info,
        'grouped_resources': dict(grouped_resources),  #
        'resource_count': sum(len(lst) for lst in grouped_resources.values()),
        'json_data': json.dumps(everything_data, indent=2, ensure_ascii=False),
        'is_main_page': False,
        'hide_nav': False,
        'hide_footer': False
    })
from django.http import JsonResponse

@require_POST
@login_required
def run_saved_query(request, query_id):
    try:
        query = SavedQuery.objects.get(id=query_id, user=request.user)
        
        
        request.session["restore_query"] = {
            "url": query.full_url,
            "full_url": query.full_url,
            "resource_type": query.resource_type,
            "query_parameters": query.query_parameters
        }

        return JsonResponse({
            "status": "success",
            "redirect_url": "/ergebnisseite/?auto_exec=true"
        })
    except SavedQuery.DoesNotExist:
        return JsonResponse({
            "status": "error",
            "message": "Gespeicherte Abfrage nicht gefunden oder nicht erlaubt"
        }, status=404)