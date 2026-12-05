import uuid
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Patient(models.Model):
    portal_user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="patient_profile", verbose_name="Usuario del portal")
    first_name = models.CharField("Nombres", max_length=100)
    last_name = models.CharField("Apellidos", max_length=100)
    birth_date = models.DateField("Fecha de nacimiento", null=True, blank=True)
    phone = models.CharField("Teléfono", max_length=30, blank=True)
    email = models.EmailField("Correo", blank=True)
    identity_number = models.CharField("Cédula de identidad (CI)", max_length=30, unique=True, null=True, blank=True)
    photo = models.FileField("Foto del paciente", upload_to="patient_photos/", blank=True)
    created_at = models.DateTimeField("Registrado", default=timezone.now)

    class Meta:
        ordering = ["last_name", "first_name"]

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def age(self):
        if not self.birth_date:
            return None
        today = timezone.localdate()
        return today.year - self.birth_date.year - ((today.month, today.day) < (self.birth_date.month, self.birth_date.day))


class ClinicalRecord(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="records")
    record_date = models.DateField("Fecha", default=timezone.localdate)
    evaluation = models.TextField("Evaluación", blank=True)
    prescribed_exercise = models.TextField("Ejercicio indicado", blank=True)
    session_notes = models.TextField("Observaciones", blank=True)
    treatment_adjustments = models.TextField("Ajustes del tratamiento", blank=True)
    daily_function = models.TextField("Cambios en actividades diarias", blank=True)
    is_discharge = models.BooleanField("Registrar alta", default=False)
    discharge_recommendations = models.TextField("Recomendaciones de alta", blank=True)
    therapist = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Fisioterapeuta")

    class Meta:
        ordering = ["-record_date", "-id"]

    def __str__(self):
        return f"{self.patient} - {self.record_date}"


class ClinicalHistory(models.Model):
    SEX_CHOICES = [("female", "Mujer"), ("male", "Hombre"), ("other", "Otro"), ("prefer_not", "Prefiere no indicarlo")]
    patient = models.OneToOneField(Patient, on_delete=models.CASCADE, related_name="clinical_history")
    sex = models.CharField("Sexo", max_length=20, choices=SEX_CHOICES, blank=True)
    occupation = models.CharField("Ocupación", max_length=150, blank=True)
    physical_activity = models.TextField("Actividad física y hábitos", blank=True)
    sports = models.CharField("Deporte o actividad", max_length=200, blank=True)
    symptoms = models.TextField("Síntomas actuales", blank=True)
    pain_location = models.CharField("Localización", max_length=200, blank=True)
    symptom_duration = models.CharField("Duración y evolución", max_length=200, blank=True)
    pain_intensity = models.PositiveSmallIntegerField("Dolor (0–10)", null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(10)])
    pain_characteristics = models.TextField("Características del dolor", blank=True)
    modifying_factors = models.TextField("Factores que modifican los síntomas", blank=True)
    medications = models.TextField("Medicación actual", blank=True)
    medical_history = models.TextField("Antecedentes médicos", blank=True)
    surgical_history = models.TextField("Antecedentes quirúrgicos", blank=True)
    family_history = models.TextField("Antecedentes familiares", blank=True)
    inspection = models.TextField("Inspección", blank=True)
    palpation = models.TextField("Palpación", blank=True)
    posture = models.TextField("Postura", blank=True)
    rom_active = models.TextField("Rango articular activo (ROM)", blank=True)
    rom_passive = models.TextField("Rango articular pasivo (ROM)", blank=True)
    muscle_tone = models.TextField("Tono muscular", blank=True)
    muscle_strength = models.TextField("Fuerza muscular", blank=True)
    neurological_assessment = models.TextField("Valoración neurológica", blank=True)
    complementary_tests = models.TextField("Pruebas complementarias", blank=True)
    daily_activities = models.TextField("Actividades de la vida diaria (AVD)", blank=True)
    physiotherapy_diagnosis = models.TextField("Diagnóstico fisioterapéutico", blank=True)
    short_term_goals = models.TextField("Metas a corto plazo", blank=True)
    mid_term_goals = models.TextField("Metas a mediano plazo", blank=True)
    long_term_goals = models.TextField("Metas a largo plazo", blank=True)
    prognosis = models.TextField("Pronóstico", blank=True)
    treatment_plan = models.TextField("Plan de tratamiento y técnicas", blank=True)
    informed_consent = models.BooleanField("Consentimiento informado registrado", default=False)
    consent_notes = models.TextField("Observaciones del consentimiento", blank=True)
    telehealth_authorized = models.BooleanField("Teleconsulta autorizada", default=False)
    telehealth_authorized_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="authorized_telehealth_histories")
    telehealth_authorized_at = models.DateTimeField("Autorizada el", null=True, blank=True)
    updated_at = models.DateTimeField("Última actualización", auto_now=True)

    class Meta:
        verbose_name = "Historia clínica"
        verbose_name_plural = "Historias clínicas"

    def __str__(self):
        return f"Historia clínica de {self.patient}"

    @property
    def age(self):
        if not self.patient.birth_date:
            return None
        today = timezone.localdate()
        birth = self.patient.birth_date
        return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


class PatientDocument(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField("Nombre del documento", max_length=150)
    file = models.FileField("Archivo PDF", upload_to="clinical_documents/")
    uploaded_at = models.DateTimeField("Cargado", auto_now_add=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return f"{self.title} - {self.patient}"


class TherapyExercise(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="exercises")
    name = models.CharField("Ejercicio", max_length=150)
    instructions = models.TextField("Indicaciones", blank=True)
    repetitions = models.PositiveSmallIntegerField("Repeticiones", default=10, validators=[MinValueValidator(1)])
    sets = models.PositiveSmallIntegerField("Series", default=3, validators=[MinValueValidator(1)])
    active = models.BooleanField("Activo", default=True)
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="assigned_exercises")
    assigned_at = models.DateTimeField("Asignado", auto_now_add=True)

    class Meta:
        ordering = ["-assigned_at"]

    def __str__(self):
        return f"{self.name} - {self.patient}"


class ExerciseProgress(models.Model):
    exercise = models.ForeignKey(TherapyExercise, on_delete=models.CASCADE, related_name="progress")
    completed_at = models.DateTimeField("Completado", auto_now_add=True)
    completed_repetitions = models.PositiveSmallIntegerField("Repeticiones realizadas", default=0)
    notes = models.CharField("Notas", max_length=250, blank=True)

    class Meta:
        ordering = ["-completed_at"]


class Appointment(models.Model):
    STATUS = [("pending", "Pendiente"), ("confirmed", "Confirmada"), ("attended", "Atendida"), ("missed", "Ausente"), ("cancelled", "Cancelada")]
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="appointments")
    therapist = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="therapy_appointments", verbose_name="Fisioterapeuta asignado")
    starts_at = models.DateTimeField("Fecha y hora")
    reason = models.CharField("Motivo", max_length=200, blank=True)
    status = models.CharField("Estado", max_length=20, choices=STATUS, default="pending")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField("Registrada", default=timezone.now)

    class Meta:
        ordering = ["starts_at"]
        constraints = [models.UniqueConstraint(fields=["therapist", "starts_at"], condition=Q(status__in=["pending", "confirmed"]), name="unique_active_therapist_slot")]

    def __str__(self):
        return f"{self.patient} - {self.starts_at}"


class ExerciseSession(models.Model):
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name="exercise_sessions")
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    title = models.CharField("Ejercicio", max_length=150)
    instructions = models.TextField("Explicación e indicaciones")
    video = models.FileField("Grabación", upload_to="exercise_sessions/%Y/%m/")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="recorded_exercise_sessions")
    created_at = models.DateTimeField("Grabada", auto_now_add=True)
    approved = models.BooleanField("Aprobada", default=False)
    approved_at = models.DateTimeField("Aprobada el", null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} - {self.appointment.patient}"


class StaffNotification(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="fimed_notifications")
    appointment = models.ForeignKey(Appointment, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications")
    title = models.CharField("Titulo", max_length=150)
    message = models.CharField("Mensaje", max_length=300)
    created_at = models.DateTimeField("Creada", auto_now_add=True)
    read_at = models.DateTimeField("Leida", null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} - {self.recipient}"


class VideoCallSession(models.Model):
    appointment = models.OneToOneField(Appointment, on_delete=models.CASCADE, related_name="video_call")
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField("Creada", auto_now_add=True)
    expires_at = models.DateTimeField("Expira")
    closed_at = models.DateTimeField("Cerrada", null=True, blank=True)

    @property
    def is_active(self):
        return self.closed_at is None and self.expires_at > timezone.now()

    def __str__(self):
        return f"Videollamada de la cita {self.appointment_id}"


class VideoCallSignal(models.Model):
    SIGNAL_CHOICES = [("offer", "Oferta"), ("answer", "Respuesta"), ("ice", "Candidato ICE"), ("hangup", "Fin"), ("record-consent", "Consentimiento de grabacion")]
    session = models.ForeignKey(VideoCallSession, on_delete=models.CASCADE, related_name="signals")
    sender_role = models.CharField(max_length=20, choices=[("physiotherapist", "Fisioterapeuta"), ("patient", "Paciente")])
    kind = models.CharField(max_length=20, choices=SIGNAL_CHOICES)
    payload = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
