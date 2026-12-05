from django.contrib import admin
from .models import Appointment, ClinicalHistory, ClinicalRecord, ExerciseProgress, Patient, PatientDocument, TherapyExercise, VideoCallSession, VideoCallSignal, StaffNotification


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("last_name", "first_name", "phone", "email")
    search_fields = ("first_name", "last_name", "phone", "email")


@admin.register(ClinicalRecord)
class ClinicalRecordAdmin(admin.ModelAdmin):
    list_display = ("patient", "record_date", "therapist")
    list_filter = ("record_date",)
    search_fields = ("patient__first_name", "patient__last_name", "evaluation")


@admin.register(ClinicalHistory)
class ClinicalHistoryAdmin(admin.ModelAdmin):
    list_display = ("patient", "sex", "occupation", "updated_at")
    search_fields = ("patient__first_name", "patient__last_name", "physiotherapy_diagnosis", "symptoms")


@admin.register(PatientDocument)
class PatientDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "patient", "uploaded_at", "uploaded_by")
    search_fields = ("title", "patient__first_name", "patient__last_name")


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("starts_at", "patient", "status", "created_by")
    list_filter = ("status", "starts_at")
    search_fields = ("patient__first_name", "patient__last_name", "reason")
    date_hierarchy = "starts_at"


@admin.register(TherapyExercise)
class TherapyExerciseAdmin(admin.ModelAdmin):
    list_display = ("name", "patient", "sets", "repetitions", "active", "assigned_by")
    list_filter = ("active",)
    search_fields = ("name", "patient__first_name", "patient__last_name")


@admin.register(ExerciseProgress)
class ExerciseProgressAdmin(admin.ModelAdmin):
    list_display = ("exercise", "completed_at", "completed_repetitions")
    list_filter = ("completed_at",)


@admin.register(VideoCallSession)
class VideoCallSessionAdmin(admin.ModelAdmin):
    list_display = ("appointment", "created_at", "expires_at", "closed_at")
    readonly_fields = ("token", "created_at")


@admin.register(VideoCallSignal)
class VideoCallSignalAdmin(admin.ModelAdmin):
    list_display = ("session", "sender_role", "kind", "created_at")
    readonly_fields = ("session", "sender_role", "kind", "payload", "created_at")


@admin.register(StaffNotification)
class StaffNotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "recipient", "created_at", "read_at")
    readonly_fields = ("title", "message", "recipient", "appointment", "created_at", "read_at")
