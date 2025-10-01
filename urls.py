"""konfig URL Configuration

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.0/topics/http/urls/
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
from django.contrib import admin
from django.urls import path
from .import views

urlpatterns = [
   

    path('', views.welcome, name='welcome'),
   
    path('neue-abfrage/', views.new_query, name='new_query'), 
   
    path('gespeicherte-abfragen/', views.gespeicherte_abfragen, name='saved_queries'),
   
    path('hilfe/', views.hilfe, name='help'),
   
    path('save_query/', views.save_query, name='save_query'),
    
    path('delete_query/<int:query_id>/', views.delete_query, name='delete_query'),

   
    path('api/fhir-proxy/', views.fhir_proxy, name='fhir_proxy'),
    
    path('fhir-gui/', views.fhir_gui, name='fhir_gui'),


    path('login/', views.login_view, name ='login'),

    path('logout/', views.logout_view, name='logout'),

    path('ergebnisseite/', views.ergebnisseite, name='ergebnisseite'),

    path('patient-detail/<str:patient_id>/', views.patient_detail, name='patient_detail'),

    path('run-query/<int:query_id>/', views.run_saved_query, name='run_saved_query')



]
