import json
import logging
import re
import secrets
import time as system_time
import calendar as calendar_module
from datetime import datetime, time, timedelta

from django.contrib import messages
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.core.mail import EmailMultiAlternatives, send_mail
from django.http import FileResponse, Http404, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.views.decorators.http import require_http_methods, require_POST

from .forms import CLINICAL_HISTORY_FIELDS, AppointmentForm, AssistantForm, ClinicalHistoryForm, ClinicalRecordForm, ExerciseProgressForm, PatientDocumentForm, PatientForm, PatientIntakeForm, PublicAppointmentLookupForm, RoleForm, UserCreateForm, AdminPasswordForm, PasswordCodeRequestForm, PasswordCodeVerifyForm, TherapyExerciseForm
from .models import Appointment, ClinicalHistory, ClinicalRecord, ExerciseProgress, ExerciseSession, Patient, PatientDocument, StaffNotification, TherapyExercise, VideoCallSession, VideoCallSignal

ROLE_NAMES = {"administrator": "Administrador", "physiotherapist": "Fisioterapeuta", "administrative": "Personal administrativo", "patient": "Paciente"}
logger = logging.getLogger(__name__)


def public_home(request):
    return render(request, "public_home.html")


def slot_is_available(dt):
    opening, closing = time.fromisoformat(settings.FIMED_BUSINESS_START), time.fromisoformat(settings.FIMED_BUSINESS_END)
    local = timezone.localtime(dt)
    time_part = local.time().replace(tzinfo=None)
    return (dt > timezone.now() and local.weekday() < 5 and opening <= time_part < closing
            and local.minute in (0, 30) and local.second == 0 and local.microsecond == 0
            and not Appointment.objects.filter(starts_at=dt, status__in=["pending", "confirmed"]).exists())


def available_therapists_at(dt):
    from django.db.models import Q
    User = get_user_model()
    providers = User.objects.filter(is_active=True, groups__name=ROLE_NAMES["physiotherapist"]).order_by("first_name", "last_name", "pk").distinct()
    return [provider for provider in providers if not Appointment.objects.filter(
        starts_at=dt, status__in=["pending", "confirmed"],
    ).filter(Q(therapist=provider) | Q(therapist__isnull=True)).exists()]


def available_slots_on(day):
    opening = time.fromisoformat(settings.FIMED_BUSINESS_START)
    closing = time.fromisoformat(settings.FIMED_BUSINESS_END)
    current = datetime.combine(day, opening)
    close_at = datetime.combine(day, closing)
    result = []
    while current < close_at:
        dt = timezone.make_aware(current, timezone.get_current_timezone())
        if dt > timezone.now():
            providers = available_therapists_at(dt)
            if providers:
                result.append({"time": current.strftime("%H:%M"), "therapists": [
                    {"id": provider.pk, "name": provider.get_full_name().strip() or provider.username}
                    for provider in providers
                ]})
        current += timedelta(minutes=30)
    return result


def names_match(patient, first_name, last_name):
    normalize = lambda value: " ".join(value.casefold().split())
    return normalize(patient.first_name) == normalize(first_name) and normalize(patient.last_name) == normalize(last_name)


def role_required(*roles):
    def decorator(view):
        @login_required
        def wrapped(request, *args, **kwargs):
            if request.user.is_superuser or request.user.groups.filter(name__in=[ROLE_NAMES[r] for r in roles]).exists():
                return view(request, *args, **kwargs)
            return HttpResponseForbidden("Tu cuenta no tiene permiso para acceder a esta sección.")
        return wrapped
    return decorator


def can_view_clinical(user):
    return user.is_superuser or user.groups.filter(name__in=[ROLE_NAMES["administrator"], ROLE_NAMES["physiotherapist"]]).exists()


def notify_operational_staff(title, message, appointment=None):
    from django.db.models import Q
    User = get_user_model()
    recipients = User.objects.filter(is_active=True).filter(
        Q(is_superuser=True) | Q(groups__name__in=[ROLE_NAMES["administrator"], ROLE_NAMES["administrative"]])
    ).distinct()
    StaffNotification.objects.bulk_create([
        StaffNotification(recipient=user, appointment=appointment, title=title, message=message[:300])
        for user in recipients
    ])


def patient_intake_sections(form, include_personal=True):
    groups = []
    if include_personal:
        groups.append(("Datos personales y contexto", "Información general, actividad física y hábitos.", ["first_name", "last_name", "birth_date", "sex", "occupation", "physical_activity", "sports", "phone", "email", "photo"]))
    groups.extend([
        ("Motivo de consulta y antecedentes", "Describe síntomas, dolor, factores asociados y antecedentes relevantes.", ["symptoms", "pain_location", "symptom_duration", "pain_intensity", "pain_characteristics", "modifying_factors", "medications", "medical_history", "surgical_history", "family_history"]),
        ("Exploración física y funcional", "Registra hallazgos de inspección, exploración y desempeño funcional.", ["inspection", "palpation", "posture", "rom_active", "rom_passive", "muscle_tone", "muscle_strength", "neurological_assessment", "complementary_tests", "daily_activities"]),
        ("Diagnóstico, objetivos y plan", "Documenta el razonamiento fisioterapéutico, las metas y el consentimiento.", ["physiotherapy_diagnosis", "short_term_goals", "mid_term_goals", "long_term_goals", "prognosis", "treatment_plan", "informed_consent", "consent_notes", "telehealth_authorized"]),
    ])
    return [{"title": title, "description": description, "fields": [form[name] for name in names if name in form.fields]} for title, description, names in groups]


def clinical_history_sections(history):
    if not history:
        return []
    definitions = [
        ("Datos y contexto", [("Sexo", "get_sex_display"), ("Ocupación", "occupation"), ("Actividad física y hábitos", "physical_activity"), ("Deporte", "sports")]),
        ("Motivo de consulta y antecedentes", [("Síntomas", "symptoms"), ("Localización", "pain_location"), ("Duración", "symptom_duration"), ("Dolor (0–10)", "pain_intensity"), ("Características", "pain_characteristics"), ("Factores que modifican síntomas", "modifying_factors"), ("Medicación", "medications"), ("Antecedentes médicos", "medical_history"), ("Antecedentes quirúrgicos", "surgical_history"), ("Antecedentes familiares", "family_history")]),
        ("Exploración física y funcional", [("Inspección", "inspection"), ("Palpación", "palpation"), ("Postura", "posture"), ("ROM activo", "rom_active"), ("ROM pasivo", "rom_passive"), ("Tono muscular", "muscle_tone"), ("Fuerza muscular", "muscle_strength"), ("Valoración neurológica", "neurological_assessment"), ("Pruebas complementarias", "complementary_tests"), ("AVD", "daily_activities")]),
        ("Diagnóstico, objetivos y plan", [("Diagnóstico fisioterapéutico", "physiotherapy_diagnosis"), ("Metas a corto plazo", "short_term_goals"), ("Metas a mediano plazo", "mid_term_goals"), ("Metas a largo plazo", "long_term_goals"), ("Pronóstico", "prognosis"), ("Plan de tratamiento", "treatment_plan"), ("Consentimiento informado", "informed_consent"), ("Observaciones del consentimiento", "consent_notes"), ("Autorizacion de teleconsulta", "telehealth_authorized")]),
    ]
    result = []
    for title, fields in definitions:
        items = []
        for label, name in fields:
            value = getattr(history, name)() if name == "get_sex_display" else getattr(history, name)
            if name == "pain_intensity" and value is not None:
                value = f"{value}/10"
            if name == "informed_consent":
                value = "Registrado" if value else "Pendiente"
            if name == "telehealth_authorized":
                value = "Autorizada por fisioterapeuta" if value else "No autorizada"
            if value not in (None, ""):
                items.append({"label": label, "value": value})
        if items:
            result.append({"title": title, "items": items})
    return result


@role_required("administrator", "physiotherapist", "administrative", "patient")
def dashboard(request):
    role_names = set(request.user.groups.values_list("name", flat=True))
    if "Fisioterapeuta" in role_names and not request.user.is_superuser and "Administrador" not in role_names:
        return redirect("patients")
    today = timezone.localdate()
    now = timezone.now()
    since = now - timedelta(days=30)
    from django.db.models import Count, Q
    appointment_scope = Appointment.objects.all()
    if "Fisioterapeuta" in role_names and not request.user.is_superuser:
        appointment_scope = appointment_scope.filter(therapist=request.user)
    attendance_by_patient = list(appointment_scope.filter(
        starts_at__gte=since, starts_at__lte=now, status__in=["attended", "missed"],
    ).values("patient_id").annotate(
        sessions=Count("id"), attended=Count("id", filter=Q(status="attended")),
    ))
    tracked_patients = len(attendance_by_patient)
    compliant_patients = sum(1 for item in attendance_by_patient if item["attended"] / item["sessions"] >= 0.8)
    attendance_total = sum(item["sessions"] for item in attendance_by_patient)
    attended_total = sum(item["attended"] for item in attendance_by_patient)
    compliance_rate = round(compliant_patients / tracked_patients * 100) if tracked_patients else 0
    session_attendance_rate = round(attended_total / attendance_total * 100) if attendance_total else 0
    exercise_videos = [
        {"title": "Ejercicios de flexión y extensión de codo", "description": "Video de apoyo para ejercicios de codo elaborado para pacientes del Hospital Universitario San Cecilio.", "video_id": "YEDYtEcKe8Y", "source": "Hospital Universitario San Cecilio", "source_url": "https://www.husc.es/especialidades/medicina_fisica_y_rehabilitacion/pacientes/videos_y_ejercicios_para_realizar_en_casa/ejercicios_de_codo"},
        {"title": "Ejercicios para rigidez de codo", "description": "Material de apoyo del servicio de Medicina Física y Rehabilitación.", "video_id": "VsABh2iqVt8", "source": "Hospital Universitario San Cecilio", "source_url": "https://www.husc.es/especialidades/medicina_fisica_y_rehabilitacion/pacientes/videos_y_ejercicios_para_realizar_en_casa/ejercicios_de_codo"},
        {"title": "Ejercicios de hombro", "description": "Video de apoyo para la realización de ejercicios de hombro.", "video_id": "owURGkqabjo", "source": "Hospital Universitario San Cecilio", "source_url": "https://www.husc.es/especialidades/medicina_fisica_y_rehabilitacion/pacientes/videos_y_ejercicios_para_realizar_en_casa/ejercicios_de_hombro"},
    ]
    if "Paciente" in role_names and not request.user.is_superuser:
        patient = getattr(request.user, "patient_profile", None)
        if patient is None:
            return render(request, "patient_dashboard.html", {"patient": None, "exercise_videos": exercise_videos, "today": today, "exercise_recordings": [], "has_appointments": False})
        return render(request, "patient_dashboard.html", {
            "patient": patient, "exercise_videos": exercise_videos, "today": today,
            "prescribed_exercises": patient.exercises.filter(active=True),
            "exercise_recordings": ExerciseSession.objects.filter(appointment__patient=patient, approved=True).select_related("appointment", "recorded_by"),
            "has_appointments": patient.appointments.exists(),
        })
    role = "Administrador" if request.user.is_superuser or "Administrador" in role_names else ("Fisioterapeuta" if "Fisioterapeuta" in role_names else "Personal administrativo")
    # Each staff role receives a dashboard tailored to its responsibilities.
    dashboard_template = {"Administrador": "dashboard_admin.html", "Fisioterapeuta": "dashboard_physio.html", "Personal administrativo": "dashboard_administrative.html"}[role]
    appointments_for_dashboard = appointment_scope
    month_start = today.replace(day=1)
    month_days = calendar_module.monthrange(today.year, today.month)[1]
    month_end = today.replace(day=month_days)
    event_days = {day.day for day in appointments_for_dashboard.filter(
        starts_at__date__gte=month_start, starts_at__date__lte=month_end,
    ).values_list("starts_at__date", flat=True)}
    calendar_weeks = [[
        {"day": day, "is_today": day == today.day, "has_event": day in event_days}
        for day in week
    ] for week in calendar_module.Calendar(firstweekday=0).monthdayscalendar(today.year, today.month)]
    return render(request, dashboard_template, {
        "patient_count": appointments_for_dashboard.values("patient_id").distinct().count() if role == "Fisioterapeuta" else Patient.objects.count(),
        "appointment_count": appointments_for_dashboard.filter(starts_at__gte=now).exclude(status="cancelled").count(),
        "today_appointments": appointments_for_dashboard.filter(starts_at__date=today).exclude(status="cancelled").select_related("patient")[:6],
        "upcoming_appointments": appointments_for_dashboard.filter(starts_at__gte=now, status__in=["pending", "confirmed"]).select_related("patient", "therapist")[:5],
        "calendar_weeks": calendar_weeks,
        "calendar_month": date_format(today, "F"),
        "calendar_year": today.year,
        "today": today,
        "compliant_patient_count": compliant_patients,
        "tracked_patient_count": tracked_patients,
        "compliance_rate": compliance_rate,
        "session_attendance_rate": session_attendance_rate,
        "exercise_videos": exercise_videos if role != "Personal administrativo" else [],
        "staff_notifications": StaffNotification.objects.filter(recipient=request.user, read_at__isnull=True).select_related("appointment", "appointment__patient")[:8],
        "role": role,
    })


@role_required("administrator", "physiotherapist")
def patients(request):
    query = request.GET.get("q", "").strip()
    results = Patient.objects.all()
    if query:
        from django.db.models import Q
        results = results.filter(Q(first_name__icontains=query) | Q(last_name__icontains=query) | Q(phone__icontains=query) | Q(email__icontains=query))
    return render(request, "patients.html", {"patients": results, "query": query})


@role_required("administrator", "physiotherapist")
def clinical_records(request):
    from django.db.models import Q
    query = request.GET.get("q", "").strip()
    scope = request.GET.get("scope", "name")
    records = ClinicalRecord.objects.select_related("patient", "therapist")
    histories = ClinicalHistory.objects.select_related("patient")
    if query and scope == "history":
        history_fields = [name for name in CLINICAL_HISTORY_FIELDS if name not in {"sex", "pain_intensity", "informed_consent"}]
        history_query = Q()
        for name in history_fields:
            history_query |= Q(**{f"{name}__icontains": query})
        histories = histories.filter(history_query)
        session_query = (Q(evaluation__icontains=query) | Q(prescribed_exercise__icontains=query)
                         | Q(session_notes__icontains=query) | Q(treatment_adjustments__icontains=query)
                         | Q(daily_function__icontains=query) | Q(discharge_recommendations__icontains=query)
                         | Q(patient__clinical_history__in=histories))
        records = records.filter(session_query).distinct()
    elif query:
        patient_query = Q(patient__first_name__icontains=query) | Q(patient__last_name__icontains=query)
        records = records.filter(patient_query)
        histories = histories.filter(Q(patient__first_name__icontains=query) | Q(patient__last_name__icontains=query))
    return render(request, "clinical_records.html", {"records": records, "histories": histories, "query": query, "scope": scope})


@role_required("administrator", "physiotherapist")
def patient_new(request):
    clinical_access = can_view_clinical(request.user)
    is_physio = request.user.groups.filter(name=ROLE_NAMES["physiotherapist"]).exists()
    form_class = PatientIntakeForm if clinical_access else PatientForm
    form = form_class(request.POST or None, request.FILES or None)
    if clinical_access and not is_physio:
        form.fields["telehealth_authorized"].disabled = True
    if request.method == "POST" and form.is_valid():
        patient = form.save()
        if is_physio:
            history = ClinicalHistory.objects.filter(patient=patient, telehealth_authorized=True).first()
            if history:
                history.telehealth_authorized_by = request.user
                history.telehealth_authorized_at = timezone.now()
                history.save(update_fields=["telehealth_authorized_by", "telehealth_authorized_at", "updated_at"])
        messages.success(request, "Paciente registrado.")
        return redirect("patient_detail", pk=patient.pk)
    if clinical_access:
        return render(request, "patient_intake.html", {"form": form, "groups": patient_intake_sections(form), "heading": "Registrar paciente e historia clínica", "is_new": True, "back_url": "patients"})
    return render(request, "form.html", {"form": form, "heading": "Registrar paciente", "back_url": "patients"})


@role_required("administrator", "physiotherapist")
def patient_edit(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    form = PatientForm(request.POST or None, request.FILES or None, instance=patient)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Datos del paciente actualizados.")
        return redirect("patient_detail", pk=patient.pk)
    return render(request, "form.html", {"form": form, "heading": "Editar paciente", "back_url": "patient_detail", "back_pk": patient.pk})


@role_required("administrator", "physiotherapist")
def patient_detail(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    clinical_access = can_view_clinical(request.user)
    history = ClinicalHistory.objects.filter(patient=patient).first() if clinical_access else None
    return render(request, "patient_detail.html", {
        "patient": patient,
        "records": patient.records.select_related("therapist") if clinical_access else [],
        "exercises": patient.exercises.prefetch_related("progress") if clinical_access else [],
        "documents": patient.documents.all() if clinical_access else [],
        "document_form": PatientDocumentForm() if clinical_access else None,
        "clinical_history": history,
        "history_sections": clinical_history_sections(history),
        "can_edit_clinical": clinical_access,
        "can_view_clinical": clinical_access,
    })


@role_required("administrator", "physiotherapist")
def patient_history_edit(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    history = ClinicalHistory.objects.filter(patient=patient).first()
    form = ClinicalHistoryForm(request.POST or None, instance=history)
    if not request.user.groups.filter(name=ROLE_NAMES["physiotherapist"]).exists():
        form.fields["telehealth_authorized"].disabled = True
    if request.method == "POST" and form.is_valid():
        form.save(patient=patient)
        messages.success(request, "Historia clínica actualizada.")
        return redirect("patient_detail", pk=patient.pk)
    return render(request, "patient_intake.html", {
        "form": form,
        "groups": patient_intake_sections(form, include_personal=False),
        "heading": f"Historia clínica · {patient}",
        "is_new": False,
        "patient": patient,
        "back_url": "patient_detail",
        "back_pk": patient.pk,
    })


@role_required("administrator", "physiotherapist")
def patient_photo(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    if not patient.photo or not patient.photo.storage.exists(patient.photo.name):
        raise Http404("Foto no encontrada")
    image = patient.photo.open("rb")
    header = image.read(12)
    image.seek(0)
    if header.startswith(b"\xff\xd8\xff"):
        content_type = "image/jpeg"
    elif header.startswith(b"\x89PNG\r\n\x1a\n"):
        content_type = "image/png"
    elif header.startswith(b"RIFF") and header[8:12] == b"WEBP":
        content_type = "image/webp"
    else:
        image.close()
        raise Http404("Formato de imagen no válido")
    response = FileResponse(image, content_type=content_type)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response


@role_required("administrator", "physiotherapist")
@require_POST
def patient_document_upload(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)
    form = PatientDocumentForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        document = form.save(commit=False)
        document.patient, document.uploaded_by = patient, request.user
        document.save()
        messages.success(request, "PDF agregado al expediente clínico.")
    else:
        errors = "; ".join(error for field_errors in form.errors.values() for error in field_errors)
        messages.error(request, errors or "No se pudo cargar el PDF. Revisa el formato y el tamaño del archivo.")
    return redirect("patient_detail", pk=patient.pk)


@role_required("administrator", "physiotherapist")
def patient_document_download(request, document_id):
    document = get_object_or_404(PatientDocument.objects.select_related("patient"), pk=document_id)
    if not document.file or not document.file.storage.exists(document.file.name):
        raise Http404("Documento no encontrado")
    source = document.file.open("rb")
    if not source.read(5).startswith(b"%PDF-"):
        source.close()
        raise Http404("Documento inválido")
    source.seek(0)
    response = FileResponse(source, as_attachment=True, filename=f"FIMED-paciente-{document.patient_id}-documento-{document.pk}.pdf", content_type="application/pdf")
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response


@role_required("administrator", "physiotherapist")
def clinical_record_new(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)
    form = ClinicalRecordForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        record = form.save(commit=False)
        record.patient, record.therapist = patient, request.user
        record.save()
        messages.success(request, "Sesión clínica guardada en el historial.")
        return redirect("patient_detail", pk=patient.pk)
    return render(request, "form.html", {"form": form, "heading": f"Nueva sesión · {patient}", "back_url": "patient_detail", "back_pk": patient.pk})


@role_required("administrator", "physiotherapist")
def exercise_new(request, patient_id):
    patient = get_object_or_404(Patient, pk=patient_id)
    form = TherapyExerciseForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        exercise = form.save(commit=False)
        exercise.patient, exercise.assigned_by = patient, request.user
        exercise.save()
        messages.success(request, "Ejercicio asignado.")
        return redirect("patient_detail", pk=patient.pk)
    return render(request, "form.html", {"form": form, "heading": f"Asignar ejercicio · {patient}", "back_url": "patient_detail", "back_pk": patient.pk})


@role_required("administrator", "physiotherapist")
@require_POST
def exercise_progress(request, exercise_id):
    exercise = get_object_or_404(TherapyExercise, pk=exercise_id)
    form = ExerciseProgressForm(request.POST)
    if form.is_valid():
        progress = form.save(commit=False)
        progress.exercise = exercise
        progress.save()
        messages.success(request, "Seguimiento del ejercicio registrado.")
    else:
        messages.error(request, "Revisa los datos del seguimiento.")
    return redirect("patient_detail", pk=exercise.patient_id)


@role_required("administrator", "physiotherapist", "administrative")
def appointments(request):
    qs = Appointment.objects.select_related("patient", "therapist")
    if request.user.groups.filter(name=ROLE_NAMES["physiotherapist"]).exists() and not request.user.is_superuser:
        qs = qs.filter(therapist=request.user)
    status = request.GET.get("estado")
    if status in {"pending", "confirmed", "attended", "missed", "cancelled"}:
        qs = qs.filter(status=status)
    items = list(qs)
    now = timezone.now()
    for appointment in items:
        appointment.can_record_attendance = appointment.status == "confirmed" and appointment.starts_at <= now
        appointment.can_reschedule = appointment.status in {"pending", "confirmed"} and appointment.starts_at > now
        appointment.can_start_video = appointment.status == "confirmed" and appointment.therapist_id == request.user.pk
        appointment.can_record_exercise = (
            request.user.groups.filter(name=ROLE_NAMES["physiotherapist"]).exists()
            and appointment.status in {"confirmed", "attended"}
            and appointment.therapist_id == request.user.pk
        )
    return render(request, "appointments.html", {"appointments": items, "status_filter": status})


@role_required("administrator", "physiotherapist", "administrative")
def appointment_new(request):
    form = AppointmentForm(request.POST or None)
    if request.user.groups.filter(name=ROLE_NAMES["physiotherapist"]).exists() and not request.user.is_superuser:
        form.fields["therapist"].queryset = get_user_model().objects.filter(pk=request.user.pk)
        form.fields["therapist"].initial = request.user
    if request.method == "POST" and form.is_valid():
        appointment = form.save(commit=False)
        appointment.status, appointment.created_by = "pending", request.user
        appointment.save()
        local_start = timezone.localtime(appointment.starts_at)
        notify_operational_staff("Nueva cita agendada", f"{appointment.patient} solicit? una cita para el {local_start:%d/%m/%Y} a las {local_start:%H:%M}.", appointment)
        messages.success(request, "Solicitud registrada. Confirma la cita cuando el horario esté coordinado.")
        return redirect("appointments")
    return render(request, "form.html", {"form": form, "heading": "Programar cita", "back_url": "appointments"})


@role_required("administrator", "physiotherapist", "administrative")
def appointment_edit(request, pk):
    appointments = Appointment.objects.all()
    if request.user.groups.filter(name=ROLE_NAMES["physiotherapist"]).exists() and not request.user.is_superuser:
        appointments = appointments.filter(therapist=request.user)
    appointment = get_object_or_404(appointments, pk=pk)
    if appointment.status not in {"pending", "confirmed"} or appointment.starts_at <= timezone.now():
        messages.error(request, "Solo se pueden reprogramar citas pendientes o confirmadas que aún no hayan comenzado.")
        return redirect("appointments")
    form = AppointmentForm(request.POST or None, instance=appointment)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Cita reprogramada.")
        return redirect("appointments")
    return render(request, "form.html", {"form": form, "heading": "Reprogramar cita", "back_url": "appointments"})


@role_required("administrator", "physiotherapist", "administrative")
@require_POST
def appointment_status(request, pk, status):
    appointments = Appointment.objects.all()
    if request.user.groups.filter(name=ROLE_NAMES["physiotherapist"]).exists() and not request.user.is_superuser:
        appointments = appointments.filter(therapist=request.user)
    appointment = get_object_or_404(appointments, pk=pk)
    if status == "cancelled" and appointment.status in {"pending", "confirmed"}:
        appointment.status = "cancelled"
        appointment.save(update_fields=["status"])
        messages.success(request, "Cita cancelada.")
    elif status == "confirmed" and appointment.status == "pending":
        appointment.status = "confirmed"
        appointment.save(update_fields=["status"])
        if appointment.therapist_id:
            local_start = timezone.localtime(appointment.starts_at)
            StaffNotification.objects.create(
                recipient=appointment.therapist, appointment=appointment,
                title="Cita confirmada",
                message=f"Cita de {appointment.patient} confirmada para el {local_start:%d/%m/%Y} a las {local_start:%H:%M}.",
            )
        delivery = []
        for recipient_kind, email, sender in (
            ("paciente", appointment.patient.email, send_appointment_confirmation),
            ("fisioterapeuta", appointment.therapist.email if appointment.therapist else "", send_therapist_appointment_confirmation),
        ):
            if not email:
                delivery.append(f"falta el correo del {recipient_kind}")
                continue
            try:
                sender(appointment)
                delivery.append(f"correo enviado al {recipient_kind}")
            except Exception as exc:
                logger.exception("Fallo SMTP al enviar correo de cita %s al %s (%s)", appointment.pk, recipient_kind, type(exc).__name__)
                delivery.append(f"no se pudo enviar al {recipient_kind} ({type(exc).__name__})")
        messages.success(request, "Cita confirmada. " + "; ".join(delivery) + ".")
    elif status in {"attended", "missed"} and appointment.status == "confirmed" and appointment.starts_at <= timezone.now():
        appointment.status = status
        appointment.save(update_fields=["status"])
        messages.success(request, "Asistencia registrada." if status == "attended" else "Cita registrada como ausente.")
    return redirect("appointments")


@role_required("administrator", "physiotherapist", "administrative")
@require_POST
def notification_read(request, pk):
    notification = get_object_or_404(StaffNotification, pk=pk, recipient=request.user)
    notification.read_at = timezone.now()
    notification.save(update_fields=["read_at"])
    return redirect("dashboard")


def send_appointment_confirmation(appointment):
    patient = appointment.patient
    local_start = timezone.localtime(appointment.starts_at)
    therapist_name = appointment.therapist.get_full_name() if appointment.therapist and appointment.therapist.get_full_name() else "Equipo de fisioterapia FIMED"
    context = {"patient_name": patient.first_name, "appointment": appointment, "starts_at": local_start, "therapist_name": therapist_name}
    text_body = render_to_string("emails/appointment_confirmed.txt", context)
    html_body = render_to_string("emails/appointment_confirmed.html", context)
    message = EmailMultiAlternatives(
        subject=f"Cita confirmada en FIMED ? {local_start:%d/%m/%Y} {local_start:%H:%M}",
        body=text_body, from_email=settings.DEFAULT_FROM_EMAIL, to=[patient.email],
    )
    message.attach_alternative(html_body, "text/html")
    message.send(fail_silently=False)


def send_therapist_appointment_confirmation(appointment):
    if not appointment.therapist or not appointment.therapist.email:
        raise ValueError("El fisioterapeuta asignado no tiene correo registrado.")
    local_start = timezone.localtime(appointment.starts_at)
    context = {"patient_name": str(appointment.patient), "appointment": appointment, "starts_at": local_start}
    text_body = render_to_string("emails/therapist_appointment_confirmed.txt", context)
    html_body = render_to_string("emails/therapist_appointment_confirmed.html", context)
    message = EmailMultiAlternatives(
        subject=f"Cita confirmada asignada en FIMED · {local_start:%d/%m/%Y} {local_start:%H:%M}",
        body=text_body, from_email=settings.DEFAULT_FROM_EMAIL, to=[appointment.therapist.email],
    )
    message.attach_alternative(html_body, "text/html")
    message.send(fail_silently=False)


def send_appointment_request_notice(appointment, recipient, recipient_kind):
    local_start = timezone.localtime(appointment.starts_at)
    context = {
        "patient_name": str(appointment.patient),
        "therapist_name": appointment.therapist.get_full_name() or appointment.therapist.username,
        "starts_at": local_start,
        "recipient_kind": recipient_kind,
    }
    message = EmailMultiAlternatives(
        subject=f"Solicitud de cita recibida en FIMED · {local_start:%d/%m/%Y} {local_start:%H:%M}",
        body=render_to_string("emails/appointment_requested.txt", context),
        from_email=settings.DEFAULT_FROM_EMAIL, to=[recipient],
    )
    message.attach_alternative(render_to_string("emails/appointment_requested.html", context), "text/html")
    message.send(fail_silently=False)


@role_required("administrator", "physiotherapist")
def pose_analysis(request):
    appointment = None
    appointment_id = request.GET.get("appointment_id")
    if appointment_id:
        appointment = get_object_or_404(
            Appointment.objects.select_related("patient", "therapist"),
            pk=appointment_id, therapist=request.user, status__in=["confirmed", "attended"],
        )
    return render(request, "pose.html", {"selected_appointment": appointment})


@role_required("physiotherapist")
@require_POST
def exercise_session_create(request, appointment_id):
    appointment = get_object_or_404(
        Appointment.objects.select_related("patient", "therapist"),
        pk=appointment_id, therapist=request.user, status__in=["confirmed", "attended"],
    )
    title = request.POST.get("title", "").strip()
    instructions = request.POST.get("instructions", "").strip()
    video = request.FILES.get("video")
    if not title or len(title) > 150 or not instructions or len(instructions) > 5000:
        return JsonResponse({"message": "Escribe el nombre y la explicación del ejercicio."}, status=400)
    if not video:
        return JsonResponse({"message": "No se recibió la grabación."}, status=400)
    if video.size > 100 * 1024 * 1024:
        return JsonResponse({"message": "La grabación supera el límite de 100 MB."}, status=413)
    extension = video.name.rsplit(".", 1)[-1].lower() if "." in video.name else ""
    if extension not in {"webm", "mp4"} or not (video.content_type or "").startswith("video/"):
        return JsonResponse({"message": "La grabación debe ser un archivo WebM o MP4."}, status=400)
    exercise_session = ExerciseSession.objects.create(
        appointment=appointment, title=title, instructions=instructions,
        video=video, recorded_by=request.user,
    )
    return JsonResponse({
        "id": exercise_session.pk,
        "approve_url": reverse("exercise_session_approve", args=[exercise_session.pk]),
        "patient_url": reverse("exercise_session_patient", args=[exercise_session.token]),
        "message": "Grabación guardada como borrador. Revísala y apruébala para compartirla con el paciente.",
    }, status=201)


@role_required("physiotherapist")
@require_POST
def exercise_session_approve(request, session_id):
    exercise_session = get_object_or_404(
        ExerciseSession.objects.select_related("appointment__patient", "recorded_by"),
        pk=session_id, recorded_by=request.user,
    )
    send_notice = not exercise_session.approved
    if send_notice:
        exercise_session.approved = True
        exercise_session.approved_at = timezone.now()
        exercise_session.save(update_fields=["approved", "approved_at"])
    patient_url = request.build_absolute_uri(reverse("exercise_session_patient", args=[exercise_session.token]))
    email_sent = False
    if send_notice and exercise_session.appointment.patient.email:
        try:
            send_mail(
                subject=f"Tu ejercicio de fisioterapia está listo: {exercise_session.title}",
                message=(f"Hola {exercise_session.appointment.patient.first_name},\n\n"
                         f"Tu fisioterapeuta aprobó el ejercicio «{exercise_session.title}».\n"
                         f"Indicaciones: {exercise_session.instructions}\n\n"
                         f"Mira la grabación aquí: {patient_url}\n"),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[exercise_session.appointment.patient.email],
                fail_silently=False,
            )
            email_sent = True
        except Exception:
            logger.exception("No se pudo enviar el enlace del ejercicio aprobado %s", exercise_session.pk)
    return JsonResponse({
        "message": "Ejercicio aprobado y visible para el paciente.",
        "patient_url": patient_url,
        "email_sent": email_sent,
    })


@require_http_methods(["GET"])
def exercise_session_patient(request, token):
    exercise_session = get_object_or_404(
        ExerciseSession.objects.select_related("appointment__patient", "recorded_by"),
        token=token, approved=True,
    )
    return render(request, "exercise_session_patient.html", {"exercise_session": exercise_session})


@require_http_methods(["GET"])
def exercise_session_video(request, token):
    exercise_session = get_object_or_404(ExerciseSession, token=token, approved=True)
    if not exercise_session.video or not exercise_session.video.storage.exists(exercise_session.video.name):
        raise Http404("Grabación no encontrada")
    content_type = "video/mp4" if exercise_session.video.name.lower().endswith(".mp4") else "video/webm"
    response = FileResponse(exercise_session.video.open("rb"), content_type=content_type)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@role_required("physiotherapist")
@require_POST
def video_session_start(request, appointment_id):
    appointment = get_object_or_404(Appointment.objects.select_related("patient", "therapist"), pk=appointment_id)
    if appointment.therapist_id != request.user.pk:
        messages.error(request, "Solo el fisioterapeuta asignado puede iniciar esta videollamada.")
        return redirect("appointments")
    if appointment.status != "confirmed":
        messages.error(request, "Confirma la cita antes de iniciar una videollamada.")
        return redirect("appointments")
    patient = appointment.patient
    if not patient.birth_date or patient.age < 18:
        messages.error(request, "La teleconsulta solo esta habilitada para pacientes adultos con fecha de nacimiento registrada.")
        return redirect("appointments")
    if not ClinicalRecord.objects.filter(patient=patient).exists():
        messages.error(request, "El paciente necesita una evaluacion previa registrada antes de una teleconsulta.")
        return redirect("appointments")
    history = ClinicalHistory.objects.filter(patient=patient).first()
    if not history or not history.informed_consent or not history.telehealth_authorized:
        messages.error(request, "Registra el consentimiento informado y la autorizacion profesional de teleconsulta en la historia clinica.")
        return redirect("appointments")
    if not patient.email:
        messages.error(request, "Registra el correo del paciente para enviar el enlace privado de la videollamada.")
        return redirect("appointments")
    VideoCallSignal.objects.filter(session__expires_at__lte=timezone.now()).delete()
    expires_at = appointment.starts_at + timedelta(hours=2)
    if expires_at <= timezone.now():
        messages.error(request, "El horario de esta cita ya vencio y no se puede abrir una sala nueva.")
        return redirect("appointments")
    call_session, created = VideoCallSession.objects.get_or_create(
        appointment=appointment, defaults={"expires_at": expires_at},
    )
    if call_session.closed_at or call_session.expires_at <= timezone.now():
        messages.error(request, "La sala anterior vencio. Programa una nueva cita para iniciar otra videollamada.")
        return redirect("appointments")
    patient_path = reverse("video_call_patient", args=[call_session.token])
    patient_url = f"{settings.FIMED_PUBLIC_BASE_URL}{patient_path}" if settings.FIMED_PUBLIC_BASE_URL else request.build_absolute_uri(patient_path)
    try:
        context = {"patient_name": patient.first_name, "starts_at": timezone.localtime(appointment.starts_at), "join_url": patient_url}
        message = EmailMultiAlternatives(
            subject="Enlace privado para tu videollamada FIMED",
            body=render_to_string("emails/video_call_invite.txt", context),
            from_email=settings.DEFAULT_FROM_EMAIL, to=[patient.email],
        )
        message.attach_alternative(render_to_string("emails/video_call_invite.html", context), "text/html")
        message.send(fail_silently=False)
        messages.success(request, "Enlace privado enviado al correo del paciente. La sala estara disponible hasta dos horas despues de la cita.")
    except Exception:
        logger.exception("No se pudo enviar el enlace de videollamada para la cita %s", appointment.pk)
        messages.warning(request, "La sala esta creada, pero no se pudo enviar el correo. Copia el enlace privado desde la pantalla de la llamada.")
    return redirect("video_call_host", session_id=call_session.pk)


@role_required("physiotherapist")
def video_call_host(request, session_id):
    call_session = get_object_or_404(VideoCallSession.objects.select_related("appointment__patient", "appointment__therapist"), pk=session_id)
    if call_session.appointment.therapist_id != request.user.pk:
        return HttpResponseForbidden("Solo el fisioterapeuta asignado puede entrar a esta sala.")
    if not call_session.is_active:
        return render(request, "video_call_expired.html", status=410)
    patient_path = reverse("video_call_patient", args=[call_session.token])
    patient_url = f"{settings.FIMED_PUBLIC_BASE_URL}{patient_path}" if settings.FIMED_PUBLIC_BASE_URL else request.build_absolute_uri(patient_path)
    return render(request, "pose.html", {"call_session": call_session, "call_role": "physiotherapist", "patient_join_url": patient_url, "stun_server": settings.FIMED_STUN_SERVER})


@require_http_methods(["GET"])
def video_call_patient(request, token):
    call_session = get_object_or_404(VideoCallSession.objects.select_related("appointment__patient", "appointment__therapist"), token=token)
    if not call_session.is_active:
        return render(request, "video_call_expired.html", status=410)
    request.session["fimed_video_call_token"] = str(call_session.token)
    request.session.modified = True
    return render(request, "pose.html", {"call_session": call_session, "call_role": "patient", "patient_join_url": "", "stun_server": settings.FIMED_STUN_SERVER})


def video_signal_exchange(request, session_id):
    call_session = get_object_or_404(VideoCallSession, pk=session_id)
    if not call_session.is_active and request.method != "GET":
        return JsonResponse({"message": "La sala de videollamada vencio o fue cerrada."}, status=410)
    if request.user.is_authenticated and call_session.appointment.therapist_id == request.user.pk:
        sender_role = "physiotherapist"
    elif request.session.get("fimed_video_call_token") == str(call_session.token):
        sender_role = "patient"
    else:
        return JsonResponse({"message": "No tienes acceso a esta sala."}, status=403)
    if request.method == "GET":
        try:
            after_id = max(0, int(request.GET.get("after", "0")))
        except ValueError:
            after_id = 0
        signals = list(call_session.signals.filter(pk__gt=after_id).exclude(sender_role=sender_role).order_by("pk")[:100])
        latest_id = call_session.signals.order_by("-pk").values_list("pk", flat=True).first() or after_id
        return JsonResponse({"signals": [{"id": item.pk, "kind": item.kind, "payload": item.payload} for item in signals], "latest_id": latest_id})
    if request.method != "POST":
        return JsonResponse({"message": "Metodo no permitido."}, status=405)
    if len(request.body) > 65536:
        return JsonResponse({"message": "La senal supera el tamano permitido."}, status=413)
    try:
        data = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"message": "La senal no tiene un formato valido."}, status=400)
    kind, payload = data.get("kind"), data.get("payload")
    if kind not in {"offer", "answer", "ice", "hangup", "record-consent"} or not isinstance(payload, dict):
        return JsonResponse({"message": "Tipo de senal no valido."}, status=400)
    call_session.signals.create(sender_role=sender_role, kind=kind, payload=payload)
    if kind == "hangup":
        call_session.closed_at = timezone.now()
        call_session.save(update_fields=["closed_at"])
    return JsonResponse({"ok": True}, status=201)


@role_required("administrator")
def build_assistant_reply(request, message):
    message = message.strip()
    availability = re.search(r"disponibilidad\s+(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})", message, re.I)
    booking = re.search(r"(solicitar|agendar)\s+(.+?)\s+(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})", message, re.I)
    confirm = re.search(r"confirmar\s+(\d+)", message, re.I)
    cancel = re.search(r"cancelar\s+(\d+)", message, re.I)
    if availability:
        try:
            dt = timezone.make_aware(datetime.strptime(" ".join(availability.groups()), "%Y-%m-%d %H:%M"))
            return "Ese horario está disponible." if slot_is_available(dt) else f"Ese horario no está disponible. Atendemos de lunes a viernes, de {settings.FIMED_BUSINESS_START} a {settings.FIMED_BUSINESS_END}, en bloques de 30 minutos."
        except ValueError:
            return "No reconocí la fecha. Usa AAAA-MM-DD HH:MM."
    if booking:
        try:
            action, name, date_text, time_text = booking.groups()
            matches = Patient.objects.filter(first_name__icontains=name.split()[0], last_name__icontains=" ".join(name.split()[1:])) if len(name.split()) > 1 else Patient.objects.none()
            dt = timezone.make_aware(datetime.strptime(f"{date_text} {time_text}", "%Y-%m-%d %H:%M"))
            if matches.count() != 1:
                return "No encontré un único paciente con ese nombre. Indica nombre y apellido tal como aparecen registrados."
            if not slot_is_available(dt):
                return "Ese horario no está disponible. Consulta disponibilidad AAAA-MM-DD HH:MM."
            status = "pending" if action.lower() == "solicitar" else "confirmed"
            patient = matches.first()
            Appointment.objects.create(patient=patient, starts_at=dt, status=status, created_by=request.user, reason="Solicitada con asistente")
            label = "Solicitud registrada y pendiente de confirmación" if status == "pending" else "Cita confirmada"
            return f"{label} para {patient} el {dt:%d/%m/%Y a las %H:%M}."
        except ValueError:
            return "No reconocí la fecha. Usa AAAA-MM-DD HH:MM."
    if confirm:
        appointment = Appointment.objects.filter(pk=confirm.group(1), status="pending").first()
        if appointment:
            appointment.status = "confirmed"
            appointment.save(update_fields=["status"])
            return f"Cita #{appointment.pk} confirmada para {appointment.patient} el {timezone.localtime(appointment.starts_at):%d/%m/%Y a las %H:%M}."
        return "No encontré una solicitud pendiente con ese número."
    if cancel:
        appointment = Appointment.objects.filter(pk=cancel.group(1)).first()
        if appointment and appointment.status in {"pending", "confirmed"}:
            appointment.status = "cancelled"
            appointment.save(update_fields=["status"])
            return f"Cita #{appointment.pk} cancelada."
        return "No encontré una cita activa con ese número."
    if re.search(r"horario|atenci[oó]n", message, re.I):
        return f"La atención es de lunes a viernes, de {settings.FIMED_BUSINESS_START} a {settings.FIMED_BUSINESS_END}, en bloques de 30 minutos."
    return "Puedo consultar disponibilidad, solicitar (solicitar Nombre Apellido AAAA-MM-DD HH:MM), agendar directamente (agendar Nombre Apellido AAAA-MM-DD HH:MM), confirmar (confirmar ID) o cancelar (cancelar ID)."


@role_required("administrator")
def assistant(request):
    form = AssistantForm(request.POST or None)
    reply = build_assistant_reply(request, form.cleaned_data["message"]) if request.method == "POST" and form.is_valid() else ""
    return render(request, "assistant.html", {"form": form, "reply": reply, "business_start": settings.FIMED_BUSINESS_START, "business_end": settings.FIMED_BUSINESS_END})


@role_required("administrator")
@require_POST
def assistant_message(request):
    form = AssistantForm(request.POST)
    if not form.is_valid():
        return JsonResponse({"reply": "Escribe un mensaje de hasta 500 caracteres."}, status=400)
    return JsonResponse({"reply": build_assistant_reply(request, form.cleaned_data["message"])})


def csrf_failure(request, reason=""):
    if request.path.rstrip("/").endswith("/asistente/disponibilidad"):
        return JsonResponse({"message": "La sesion del asistente expiro o el formulario quedo desactualizado. Recarga la pagina e intentalo nuevamente."}, status=403)
    from django.views.csrf import csrf_failure as default_csrf_failure
    return default_csrf_failure(request, reason=reason)


@require_POST
def assistant_booking(request):
    try:
        return _assistant_booking(request)
    except Exception:
        logger.exception("Error procesando consulta publica de disponibilidad FIMED")
        return JsonResponse({"message": "Ocurrio un error interno al consultar disponibilidad. Intenta otra vez o contacta al centro."}, status=500)


def _assistant_booking(request):
    """Public, structured availability lookup and appointment request endpoint."""
    now_stamp = int(timezone.now().timestamp())
    attempts = [stamp for stamp in request.session.get("public_booking_attempts", []) if now_stamp - stamp < 600]
    if len(attempts) >= 25:
        return JsonResponse({"message": "Hiciste varias consultas seguidas. Espera unos minutos y vuelve a intentarlo."}, status=429)
    attempts.append(now_stamp)
    request.session["public_booking_attempts"] = attempts

    form = PublicAppointmentLookupForm(request.POST)
    if not form.is_valid():
        errors = [error for field_errors in form.errors.values() for error in field_errors]
        return JsonResponse({"message": " ".join(errors) or "Revisa los datos ingresados."}, status=400)

    data = form.cleaned_data
    existing = Patient.objects.filter(identity_number__iexact=data["identity_number"]).first()
    if existing and not names_match(existing, data["first_name"], data["last_name"]):
        return JsonResponse({"message": "No pudimos validar estos datos. Revisa el nombre, apellido y CI."}, status=400)

    if data["action"] == "availability":
        notify_operational_staff("Consulta de disponibilidad", f"{data['first_name']} {data['last_name']} consult? disponibilidad para el {data['appointment_date']:%d/%m/%Y}.")
        slots = available_slots_on(data["appointment_date"])
        active_therapists = get_user_model().objects.filter(
            is_active=True, groups__name=ROLE_NAMES["physiotherapist"],
        ).distinct().count()
        if not active_therapists:
            summary = "El centro aun no tiene fisioterapeutas activos asignados. El administrador debe crear un usuario con rol Fisioterapeuta para habilitar las citas."
        elif slots:
            summary = f"Hay {len(slots)} horarios disponibles para esa fecha, de 09:00 a 16:00."
        else:
            summary = "Los fisioterapeutas ya tienen citas para esa fecha. Prueba otro dia habil."
        return JsonResponse({"message": summary, "slots": slots})

    try:
        requested_time = time.fromisoformat(data["slot"])
    except (TypeError, ValueError):
        return JsonResponse({"message": "Selecciona uno de los horarios disponibles."}, status=400)
    opening, closing = time.fromisoformat(settings.FIMED_BUSINESS_START), time.fromisoformat(settings.FIMED_BUSINESS_END)
    if not (opening <= requested_time < closing) or requested_time.minute not in (0, 30) or requested_time.second:
        return JsonResponse({"message": "Selecciona uno de los horarios disponibles."}, status=400)
    starts_at = timezone.make_aware(datetime.combine(data["appointment_date"], requested_time), timezone.get_current_timezone())

    from django.db import IntegrityError, transaction
    try:
        with transaction.atomic():
            patient = Patient.objects.select_for_update().filter(identity_number__iexact=data["identity_number"]).first()
            if patient and not names_match(patient, data["first_name"], data["last_name"]):
                return JsonResponse({"message": "No pudimos validar estos datos. Revisa el nombre, apellido y CI."}, status=400)
            if patient and patient.email and patient.email.casefold() != data["email"].casefold():
                return JsonResponse({"message": "El correo no coincide con el registrado. Contacta al centro para actualizarlo."}, status=400)
            if not patient:
                patient = Patient.objects.create(
                    first_name=data["first_name"], last_name=data["last_name"],
                    identity_number=data["identity_number"], email=data["email"],
                )
            elif not patient.email:
                patient.email = data["email"]
                patient.save(update_fields=["email"])
            therapists = available_therapists_at(starts_at)
            therapist_id = request.POST.get("therapist_id")
            therapist = next((provider for provider in therapists if str(provider.pk) == therapist_id), None)
            if not therapist:
                return JsonResponse({"message": "Ese fisioterapeuta ya no esta disponible. Consulta nuevamente los horarios."}, status=409)
            appointment = Appointment.objects.create(
                patient=patient, therapist=therapist, starts_at=starts_at,
                status="pending", reason="Solicitud desde el asistente web",
            )
    except IntegrityError:
        return JsonResponse({"message": "Ese horario acaba de ocuparse. Consulta nuevamente la disponibilidad."}, status=409)
    local_start = timezone.localtime(appointment.starts_at)
    notify_operational_staff("Nueva cita agendada", f"{appointment.patient} solicit? una cita para el {local_start:%d/%m/%Y} a las {local_start:%H:%M}.", appointment)
    mail_errors = []
    for recipient_kind, recipient in (("paciente", patient.email), ("fisioterapeuta", therapist.email)):
        if not recipient:
            mail_errors.append(f"falta el correo del {recipient_kind}")
            continue
        try:
            send_appointment_request_notice(appointment, recipient, recipient_kind)
        except Exception as exc:
            logger.exception("Fallo SMTP al avisar solicitud de cita %s a %s (%s)", appointment.pk, recipient_kind, type(exc).__name__)
            mail_errors.append(f"no se pudo enviar el aviso al {recipient_kind}")
    summary = f"Solicitud recibida para el {starts_at:%d/%m/%Y} a las {starts_at:%H:%M}. El centro debe confirmar la cita."
    if mail_errors:
        summary += " El sistema la registró, pero " + " y ".join(mail_errors) + "."
    else:
        summary += " Enviamos un aviso al correo del paciente y del fisioterapeuta."
    return JsonResponse({"message": summary, "request_id": appointment.pk}, status=201)


@role_required("administrator")
def user_roles(request):
    User = get_user_model()
    if request.method == "POST":
        action = request.POST.get("action", "role")
        if action == "create":
            form = UserCreateForm(request.POST)
            if form.is_valid():
                data = form.cleaned_data
                user = User.objects.create_user(username=data["username"], email=data["email"], first_name=data["first_name"], last_name=data["last_name"], password=data["password"])
                group, _ = Group.objects.get_or_create(name=ROLE_NAMES[data["role"]])
                user.groups.set([group])
                if data["role"] == "patient":
                    data["patient"].portal_user = user
                    data["patient"].save(update_fields=["portal_user"])
                messages.success(request, f"Cuenta creada para {user.get_full_name()} con rol {group.name}.")
            else:
                messages.error(request, "Revisa los datos del nuevo usuario: " + " ".join(error for errors in form.errors.values() for error in errors))
        elif action == "password":
            user = get_object_or_404(User, pk=request.POST.get("user_id"))
            form = AdminPasswordForm(request.POST)
            if form.is_valid() and not user.is_superuser:
                user.set_password(form.cleaned_data["password"])
                user.save(update_fields=["password"])
                messages.success(request, f"Contrasena actualizada para {user.username}.")
            else:
                messages.error(request, "La contrasena debe tener al menos 8 caracteres. No se cambia la clave del superusuario desde esta pantalla.")
        else:
            user = get_object_or_404(User, pk=request.POST.get("user_id"))
            form = RoleForm(request.POST)
            if form.is_valid() and not user.is_superuser:
                selected_role = form.cleaned_data["role"]
                if selected_role == "patient" and not hasattr(user, "patient_profile"):
                    messages.error(request, "Para asignar el rol Paciente, crea la cuenta desde el formulario y vincúlala a su ficha clínica.")
                else:
                    group, _ = Group.objects.get_or_create(name=ROLE_NAMES[selected_role])
                    user.groups.set([group])
                    messages.success(request, f"Rol actualizado para {user.username}.")
            elif user.is_superuser:
                messages.error(request, "No se puede cambiar el rol de un superusuario desde esta pantalla.")
        return redirect("user_roles")
    return render(request, "users.html", {"users": User.objects.prefetch_related("groups").all(), "roles": RoleForm.ROLE_CHOICES, "create_form": UserCreateForm(), "password_form": AdminPasswordForm()})


@require_http_methods(["GET", "POST"])
def password_code_request(request):
    form = PasswordCodeRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        User = get_user_model()
        users = list(User.objects.filter(email__iexact=form.cleaned_data["email"], is_active=True)[:2])
        if len(users) == 1:
            code = f"{secrets.randbelow(1_000_000):06d}"
            try:
                send_mail("Codigo para cambiar tu contrasena en FIMED", f"Tu codigo de seguridad es {code}. Vence en 10 minutos. Si no solicitaste este cambio, ignora este mensaje.", settings.DEFAULT_FROM_EMAIL, [users[0].email], fail_silently=False)
                request.session["password_code"] = {"user_id": users[0].pk, "hash": make_password(code), "expires": int(system_time.time()) + 600, "attempts": 0}
                request.session.modified = True
            except Exception:
                messages.error(request, "No pudimos enviar el correo. Contacta al administrador para configurar el servicio de correo.")
                return render(request, "password_code.html", {"step": "request", "form": form})
        messages.success(request, "Si el correo corresponde a una cuenta activa, enviaremos un codigo valido durante 10 minutos.")
        return redirect("password_code_request")
    return render(request, "password_code.html", {"step": "request", "form": form})


@require_http_methods(["GET", "POST"])
def password_code_verify(request):
    state = request.session.get("password_code")
    if not state or state.get("expires", 0) < int(system_time.time()):
        request.session.pop("password_code", None)
        messages.error(request, "El codigo vencio o no existe. Solicita uno nuevo.")
        return redirect("password_code_request")
    form = PasswordCodeVerifyForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        state["attempts"] = state.get("attempts", 0) + 1
        request.session["password_code"] = state
        if state["attempts"] > 5:
            request.session.pop("password_code", None)
            messages.error(request, "Se supero el maximo de intentos. Solicita un codigo nuevo.")
            return redirect("password_code_request")
        if not check_password(form.cleaned_data["code"], state["hash"]):
            form.add_error("code", "El codigo no es correcto.")
        else:
            user = get_object_or_404(get_user_model(), pk=state["user_id"], is_active=True)
            user.set_password(form.cleaned_data["password"])
            user.save(update_fields=["password"])
            request.session.pop("password_code", None)
            messages.success(request, "Contrasena actualizada. Ya puedes iniciar sesion.")
            return redirect("login")
    return render(request, "password_code.html", {"step": "verify", "form": form})
