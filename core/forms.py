from datetime import time
import re
from django import forms
from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.core.validators import validate_email
from .models import Appointment, ClinicalHistory, ClinicalRecord, ExerciseProgress, Patient, PatientDocument, TherapyExercise


CLINICAL_HISTORY_FIELDS = [
    "sex", "occupation", "physical_activity", "sports", "symptoms", "pain_location", "symptom_duration",
    "pain_intensity", "pain_characteristics", "modifying_factors", "medications", "medical_history",
    "surgical_history", "family_history", "inspection", "palpation", "posture", "rom_active", "rom_passive",
    "muscle_tone", "muscle_strength", "neurological_assessment", "complementary_tests", "daily_activities",
    "physiotherapy_diagnosis", "short_term_goals", "mid_term_goals", "long_term_goals", "prognosis",
    "treatment_plan", "informed_consent", "consent_notes", "telehealth_authorized",
]


class ClinicalHistoryForm(forms.Form):
    sex = forms.ChoiceField(label="Sexo", choices=[("", "Selecciona una opción"), *ClinicalHistory.SEX_CHOICES], required=False)
    occupation = forms.CharField(label="Ocupación", max_length=150, required=False)
    physical_activity = forms.CharField(label="Actividad física y hábitos", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    sports = forms.CharField(label="Deporte o actividad", max_length=200, required=False)
    symptoms = forms.CharField(label="Síntomas actuales", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    pain_location = forms.CharField(label="Localización", max_length=200, required=False)
    symptom_duration = forms.CharField(label="Duración y evolución", max_length=200, required=False)
    pain_intensity = forms.IntegerField(label="Intensidad del dolor (0–10)", min_value=0, max_value=10, required=False, widget=forms.NumberInput(attrs={"min": 0, "max": 10}))
    pain_characteristics = forms.CharField(label="Características del dolor", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    modifying_factors = forms.CharField(label="Factores que modifican los síntomas", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    medications = forms.CharField(label="Medicación actual", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    medical_history = forms.CharField(label="Antecedentes médicos", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    surgical_history = forms.CharField(label="Antecedentes quirúrgicos", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    family_history = forms.CharField(label="Antecedentes familiares", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    inspection = forms.CharField(label="Inspección", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    palpation = forms.CharField(label="Palpación", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    posture = forms.CharField(label="Postura", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    rom_active = forms.CharField(label="Rango articular activo (ROM)", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    rom_passive = forms.CharField(label="Rango articular pasivo (ROM)", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    muscle_tone = forms.CharField(label="Tono muscular", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    muscle_strength = forms.CharField(label="Fuerza muscular", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    neurological_assessment = forms.CharField(label="Valoración neurológica", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    complementary_tests = forms.CharField(label="Pruebas complementarias", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    daily_activities = forms.CharField(label="Actividades de la vida diaria (AVD)", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    physiotherapy_diagnosis = forms.CharField(label="Diagnóstico fisioterapéutico", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    short_term_goals = forms.CharField(label="Metas a corto plazo", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    mid_term_goals = forms.CharField(label="Metas a mediano plazo", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    long_term_goals = forms.CharField(label="Metas a largo plazo", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    prognosis = forms.CharField(label="Pronóstico", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    treatment_plan = forms.CharField(label="Plan de tratamiento, técnicas y ejercicios", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    informed_consent = forms.BooleanField(label="Consentimiento informado registrado", required=False)
    consent_notes = forms.CharField(label="Observaciones del consentimiento", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    telehealth_authorized = forms.BooleanField(label="Adulto evaluado, con consentimiento informado, y autorizado para teleconsulta por el fisioterapeuta", required=False)

    def __init__(self, *args, instance=None, **kwargs):
        self.instance = instance
        initial = kwargs.pop("initial", {})
        if instance:
            initial = {name: getattr(instance, name) for name in CLINICAL_HISTORY_FIELDS} | initial
        super().__init__(*args, initial=initial, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-check-input" if isinstance(field.widget, forms.CheckboxInput) else ("form-select" if isinstance(field.widget, forms.Select) else "form-control")

    def save(self, patient=None):
        history = self.instance or ClinicalHistory(patient=patient)
        for name in CLINICAL_HISTORY_FIELDS:
            setattr(history, name, self.cleaned_data.get(name))
        history.save()
        self.instance = history
        return history


class PatientForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")
        self.fields["photo"].widget.attrs["accept"] = "image/jpeg,image/png,image/webp"

    def clean_birth_date(self):
        birth_date = self.cleaned_data.get("birth_date")
        if birth_date and birth_date > timezone.localdate():
            raise forms.ValidationError("La fecha de nacimiento no puede estar en el futuro.")
        return birth_date

    def clean_photo(self):
        upload = self.cleaned_data.get("photo")
        if not isinstance(upload, UploadedFile):
            return upload
        if upload.size > 5 * 1024 * 1024:
            raise forms.ValidationError("La foto no puede superar 5 MB.")
        header = upload.read(12)
        upload.seek(0)
        valid = header.startswith(b"\xff\xd8\xff") or header.startswith(b"\x89PNG\r\n\x1a\n") or (header.startswith(b"RIFF") and header[8:12] == b"WEBP")
        if not valid:
            raise forms.ValidationError("Carga una imagen JPG, PNG o WebP válida.")
        return upload

    def clean_identity_number(self):
        identity = self.cleaned_data.get("identity_number")
        return re.sub(r"\s+", "", identity).upper() if identity else None

    class Meta:
        model = Patient
        fields = ["first_name", "last_name", "identity_number", "birth_date", "phone", "email", "photo"]
        widgets = {"birth_date": forms.DateInput(attrs={"type": "date"})}


class PatientIntakeForm(PatientForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in ClinicalHistoryForm.base_fields.items():
            self.fields[name] = field.__deepcopy__({})
            widget = self.fields[name].widget
            widget.attrs["class"] = "form-check-input" if isinstance(widget, forms.CheckboxInput) else ("form-select" if isinstance(widget, forms.Select) else "form-control")

    def save(self, commit=True):
        patient = super().save(commit=False)
        if not commit:
            return patient
        with transaction.atomic():
            patient.save()
            ClinicalHistory.objects.update_or_create(
                patient=patient,
                defaults={name: self.cleaned_data.get(name) for name in CLINICAL_HISTORY_FIELDS},
            )
            self.save_m2m()
        return patient


class AppointmentForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-select" if isinstance(field.widget, forms.Select) else "form-control")
        self.fields["therapist"].queryset = get_user_model().objects.filter(is_active=True, groups__name="Fisioterapeuta").distinct().order_by("first_name", "last_name")
        self.fields["therapist"].required = False

    class Meta:
        model = Appointment
        fields = ["patient", "therapist", "starts_at", "reason"]
        widgets = {"starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"})}

    def clean_starts_at(self):
        starts_at = self.cleaned_data["starts_at"]
        if timezone.is_naive(starts_at):
            starts_at = timezone.make_aware(starts_at, timezone.get_current_timezone())
        if starts_at <= timezone.now():
            raise forms.ValidationError("Selecciona una fecha y hora futuras.")
        local_start = timezone.localtime(starts_at)
        opening = time.fromisoformat(settings.FIMED_BUSINESS_START)
        closing = time.fromisoformat(settings.FIMED_BUSINESS_END)
        if local_start.weekday() >= 5 or not (opening <= local_start.time().replace(tzinfo=None) < closing) or local_start.minute not in (0, 30) or local_start.second or local_start.microsecond:
            raise forms.ValidationError("Elige un día hábil y un bloque de 30 minutos dentro del horario de atención.")
        conflicts = Appointment.objects.filter(starts_at=starts_at, status__in=["pending", "confirmed"])
        therapist = self.cleaned_data.get("therapist")
        if therapist:
            conflicts = conflicts.filter(Q(therapist=therapist) | Q(therapist__isnull=True))
        if self.instance.pk:
            conflicts = conflicts.exclude(pk=self.instance.pk)
        if conflicts.exists():
            raise forms.ValidationError("Ese horario ya está ocupado.")
        return starts_at


class ClinicalRecordForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-check-input" if isinstance(field.widget, forms.CheckboxInput) else "form-control")

    class Meta:
        model = ClinicalRecord
        fields = ["record_date", "evaluation", "prescribed_exercise", "session_notes", "treatment_adjustments", "daily_function", "is_discharge", "discharge_recommendations"]
        widgets = {"record_date": forms.DateInput(attrs={"type": "date"})}


class PatientDocumentForm(forms.ModelForm):
    class Meta:
        model = PatientDocument
        fields = ["title", "file"]
        widgets = {"file": forms.ClearableFileInput(attrs={"accept": "application/pdf,.pdf"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["title"].widget.attrs["class"] = "form-control"
        self.fields["file"].widget.attrs.update({"class": "form-control", "accept": "application/pdf,.pdf"})

    def clean_file(self):
        upload = self.cleaned_data.get("file")
        if not isinstance(upload, UploadedFile):
            return upload
        if upload.size > 15 * 1024 * 1024:
            raise forms.ValidationError("El PDF no puede superar 15 MB.")
        if not upload.read(5).startswith(b"%PDF-"):
            upload.seek(0)
            raise forms.ValidationError("El archivo no parece ser un PDF válido.")
        upload.seek(0)
        return upload


class TherapyExerciseForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-select" if isinstance(field.widget, forms.Select) else "form-control")

    class Meta:
        model = TherapyExercise
        fields = ["name", "instructions", "repetitions", "sets", "active"]


class ExerciseProgressForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")

    class Meta:
        model = ExerciseProgress
        fields = ["completed_repetitions", "notes"]


class RoleForm(forms.Form):
    ROLE_CHOICES = [("administrator", "Administrador"), ("physiotherapist", "Fisioterapeuta"), ("administrative", "Personal administrativo"), ("patient", "Paciente")]
    role = forms.ChoiceField(label="Rol", choices=ROLE_CHOICES)


class UserCreateForm(forms.Form):
    username = forms.CharField(label="Usuario", max_length=150)
    first_name = forms.CharField(label="Nombre", max_length=150)
    last_name = forms.CharField(label="Apellido", max_length=150)
    email = forms.EmailField(label="Correo electronico")
    role = forms.ChoiceField(label="Rol", choices=RoleForm.ROLE_CHOICES)
    password = forms.CharField(label="Contrasena temporal", min_length=8, widget=forms.PasswordInput)
    patient = forms.ModelChoiceField(label="Ficha del paciente", queryset=Patient.objects.filter(portal_user__isnull=True), required=False, help_text="Vincula la cuenta con su ficha clínica.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if get_user_model().objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Ese nombre de usuario ya esta en uso.")
        return username

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("role") == "patient" and not cleaned.get("patient"):
            self.add_error("patient", "Selecciona la ficha clínica que pertenece a esta cuenta.")
        if cleaned.get("role") != "patient" and cleaned.get("patient"):
            self.add_error("patient", "La ficha solo se vincula a cuentas con rol Paciente.")
        return cleaned


class AdminPasswordForm(forms.Form):
    password = forms.CharField(label="Nueva contrasena", min_length=8, widget=forms.PasswordInput)


class PasswordCodeRequestForm(forms.Form):
    email = forms.EmailField(label="Correo electronico")


class PasswordCodeVerifyForm(forms.Form):
    code = forms.CharField(label="Codigo de 6 digitos", min_length=6, max_length=6)
    password = forms.CharField(label="Nueva contrasena", min_length=8, widget=forms.PasswordInput)
    password_confirm = forms.CharField(label="Repite la contrasena", min_length=8, widget=forms.PasswordInput)

    def clean_code(self):
        code = self.cleaned_data["code"].strip()
        if not code.isdigit():
            raise forms.ValidationError("El codigo debe contener 6 digitos.")
        return code

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password") and cleaned.get("password_confirm") and cleaned["password"] != cleaned["password_confirm"]:
            self.add_error("password_confirm", "Las contrasenas no coinciden.")
        return cleaned


class AssistantForm(forms.Form):
    message = forms.CharField(label="¿En qué te ayudo?", max_length=500, widget=forms.TextInput(attrs={"placeholder": "Ej.: disponibilidad 2026-12-10 09:30"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["message"].widget.attrs["class"] = "form-control"


class PublicAppointmentLookupForm(forms.Form):
    first_name = forms.CharField(label="Nombre", max_length=100)
    last_name = forms.CharField(label="Apellido", max_length=100)
    identity_number = forms.CharField(label="Cédula de identidad (CI)", max_length=30)
    email = forms.EmailField(label="Correo para confirmacion de cita")
    appointment_date = forms.DateField(label="Fecha", widget=forms.DateInput(attrs={"type": "date"}))
    action = forms.ChoiceField(choices=[("availability", "Consultar disponibilidad"), ("request", "Solicitar horario")], widget=forms.HiddenInput(), required=False)
    slot = forms.CharField(required=False, widget=forms.HiddenInput())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name not in {"action", "slot"}:
                field.widget.attrs["class"] = "form-control"

    def clean_first_name(self):
        value = " ".join(self.cleaned_data["first_name"].split())
        if len(value) < 2:
            raise forms.ValidationError("Escribe el nombre completo.")
        return value

    def clean_last_name(self):
        value = " ".join(self.cleaned_data["last_name"].split())
        if len(value) < 2:
            raise forms.ValidationError("Escribe el apellido completo.")
        return value

    def clean_identity_number(self):
        value = re.sub(r"\s+", "", self.cleaned_data["identity_number"]).upper()
        if not re.fullmatch(r"[A-Z0-9./-]{4,30}", value):
            raise forms.ValidationError("Ingresa un CI válido, sin espacios.")
        return value

    def clean_appointment_date(self):
        value = self.cleaned_data["appointment_date"]
        if value <= timezone.localdate():
            raise forms.ValidationError("Selecciona una fecha futura.")
        if value.weekday() >= 5:
            raise forms.ValidationError("La atención está disponible de lunes a viernes.")
        return value

    def clean_action(self):
        return self.cleaned_data.get("action") or "availability"


class FimedAuthenticationForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
