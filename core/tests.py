import tempfile
from datetime import date, datetime, timedelta

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core import mail
from django.test import TestCase, override_settings
import re
from django.urls import reverse
from django.utils import timezone

from .models import Appointment, ClinicalHistory, ClinicalRecord, ExerciseProgress, Patient, PatientDocument, StaffNotification, TherapyExercise, VideoCallSession


def next_weekday_at(hour=10):
    candidate = timezone.localtime(timezone.now()) + timedelta(days=1)
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return candidate.replace(hour=hour, minute=0, second=0, microsecond=0)


class FimedWorkflowTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "admin@example.com", "secret")
        self.physio = User.objects.create_user("physio", password="secret")
        Group.objects.get(name="Fisioterapeuta").user_set.add(self.physio)
        self.frontdesk = User.objects.create_user("frontdesk", password="secret")
        Group.objects.get(name="Personal administrativo").user_set.add(self.frontdesk)
        self.patient = Patient.objects.create(first_name="Ana", last_name="Pérez")


    def test_public_assistant_csrf_errors_are_json(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True, HTTP_HOST="localhost")
        response = client.post(reverse("assistant_booking"), {"first_name": "Ana"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertIn("message", response.json())

    def test_public_assistant_shows_calendar_and_identity_fields(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, 'type="date"')
        self.assertContains(response, 'name="first_name"')
        self.assertContains(response, 'name="last_name"')
        self.assertContains(response, 'name="identity_number"')

    def test_public_assistant_explains_when_no_therapists_are_assigned(self):
        Group.objects.get(name="Fisioterapeuta").user_set.remove(self.physio)
        appointment_day = next_weekday_at().date() + timedelta(days=7)
        while appointment_day.weekday() >= 5:
            appointment_day += timedelta(days=1)
        response = self.client.post(reverse("assistant_booking"), {
            "first_name": "Cliente", "last_name": "Prueba", "identity_number": "1234567",
            "email": "cliente@example.com", "appointment_date": appointment_day.isoformat(),
            "action": "availability",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["slots"], [])
        self.assertIn("administrador debe crear", response.json()["message"])

    def test_public_assistant_returns_slots_and_creates_pending_request(self):
        appointment_day = next_weekday_at().date() + timedelta(days=7)
        while appointment_day.weekday() >= 5:
            appointment_day += timedelta(days=1)
        second_physio = User.objects.create_user("physio2", password="secret", first_name="Laura", last_name="Lopez")
        Group.objects.get(name="Fisioterapeuta").user_set.add(second_physio)
        payload = {
            "first_name": "Cliente", "last_name": "Prueba", "identity_number": "1234567", "email": "cliente@example.com",
            "appointment_date": appointment_day.isoformat(), "action": "availability",
        }
        response = self.client.post(reverse("assistant_booking"), payload)
        self.assertEqual(response.status_code, 200)
        slots = response.json()["slots"]
        self.assertTrue(slots)
        self.assertEqual(slots[0]["time"], "09:00")
        self.assertEqual(len(slots[0]["therapists"]), 2)
        self.assertEqual(slots[-1]["time"], "15:30")
        payload.update(action="request", slot=slots[0]["time"], therapist_id=second_physio.pk)
        response = self.client.post(reverse("assistant_booking"), payload)
        self.assertEqual(response.status_code, 201)
        patient = Patient.objects.get(identity_number="1234567")
        self.assertEqual(patient.email, "cliente@example.com")
        appointment = Appointment.objects.get(patient=patient)
        self.assertEqual(appointment.status, "pending")
        self.assertEqual(appointment.therapist, second_physio)

    def test_public_assistant_rejects_identity_name_mismatch(self):
        self.patient.identity_number = "7654321"
        self.patient.save()
        response = self.client.post(reverse("assistant_booking"), {
            "first_name": "Otra", "last_name": "Persona", "identity_number": "7654321", "email": "otra@example.com",
            "appointment_date": (next_weekday_at().date() + timedelta(days=7)).isoformat(),
            "action": "availability",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Patient.objects.count(), 1)

    def test_login_required_for_dashboard(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)

    def test_login_dashboard_agenda_and_role_pages_render(self):
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)
        self.client.force_login(self.admin)
        dashboard = self.client.get(reverse("dashboard"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, "assistantPanel")
        self.assertContains(dashboard, "Necesitas ayuda?")
        self.client.force_login(self.physio)
        self.assertContains(self.client.get(reverse("dashboard")), "assistantPanel")
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("appointments")).status_code, 200)
        self.assertEqual(self.client.get(reverse("user_roles")).status_code, 200)

    def test_patient_creation_and_edit(self):
        self.client.force_login(self.frontdesk)
        response = self.client.post(reverse("patient_new"), {"first_name": "Luis", "last_name": "Rojas", "phone": "70000000", "email": ""})
        created = Patient.objects.get(first_name="Luis")
        self.assertRedirects(response, reverse("patient_detail", args=[created.pk]))
        response = self.client.post(reverse("patient_edit", args=[created.pk]), {"first_name": "Luis", "last_name": "Vargas", "phone": "70000000", "email": ""})
        created.refresh_from_db()
        self.assertEqual(created.last_name, "Vargas")
        self.assertEqual(response.status_code, 302)

    def test_clinician_patient_registration_saves_full_intake(self):
        self.client.force_login(self.physio)
        response = self.client.get(reverse("patient_new"))
        self.assertContains(response, "Exploración física y funcional")
        self.assertContains(response, "Diagnóstico, objetivos y plan")
        response = self.client.post(reverse("patient_new"), {
            "first_name": "Marta", "last_name": "López", "birth_date": "1990-05-10", "phone": "", "email": "",
            "sex": "female", "occupation": "Docente", "physical_activity": "Camina a diario", "sports": "Natación",
            "symptoms": "Dolor al levantar el brazo", "pain_location": "Hombro derecho", "symptom_duration": "Tres semanas",
            "pain_intensity": "6", "pain_characteristics": "Punzante", "modifying_factors": "Empeora al elevar",
            "medications": "", "medical_history": "", "surgical_history": "", "family_history": "",
            "inspection": "Leve limitación", "palpation": "Sensibilidad local", "posture": "Hombro adelantado",
            "rom_active": "90 grados", "rom_passive": "120 grados", "muscle_tone": "Normal", "muscle_strength": "4/5",
            "neurological_assessment": "Sin alteraciones", "complementary_tests": "Ninguna", "daily_activities": "Dificultad para vestirse",
            "physiotherapy_diagnosis": "Limitación funcional de hombro", "short_term_goals": "Reducir dolor",
            "mid_term_goals": "Mejorar ROM", "long_term_goals": "Retomar natación", "prognosis": "Favorable",
            "treatment_plan": "Movilidad y fortalecimiento progresivo", "informed_consent": "on", "consent_notes": "Explicado y aceptado",
        })
        self.assertEqual(response.status_code, 302)
        patient = Patient.objects.get(first_name="Marta")
        history = ClinicalHistory.objects.get(patient=patient)
        self.assertEqual(history.pain_intensity, 6)
        self.assertTrue(history.informed_consent)
        self.assertEqual(patient.age, timezone.localdate().year - 1990 - ((timezone.localdate().month, timezone.localdate().day) < (5, 10)))

    def test_patient_history_can_be_updated_and_pain_scale_is_bounded(self):
        self.client.force_login(self.physio)
        response = self.client.post(reverse("patient_history_edit", args=[self.patient.pk]), {"sex": "", "occupation": "", "physical_activity": "", "sports": "", "symptoms": "Dolor lumbar", "pain_location": "Espalda baja", "symptom_duration": "1 semana", "pain_intensity": 12})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors["pain_intensity"])
        self.assertFalse(ClinicalHistory.objects.filter(patient=self.patient).exists())
        response = self.client.post(reverse("patient_history_edit", args=[self.patient.pk]), {"sex": "", "occupation": "", "physical_activity": "", "sports": "", "symptoms": "Dolor lumbar", "pain_location": "Espalda baja", "symptom_duration": "1 semana", "pain_intensity": 4})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ClinicalHistory.objects.get(patient=self.patient).pain_intensity, 4)

    def test_patient_search_and_clinical_privacy(self):
        self.patient.phone = "555-0100"
        self.patient.save()
        ClinicalRecord.objects.create(patient=self.patient, evaluation="Detalle clínico reservado")
        self.client.force_login(self.frontdesk)
        self.assertContains(self.client.get(reverse("patients") + "?q=555-0100"), "Ana Pérez")
        response = self.client.get(reverse("patient_detail", args=[self.patient.pk]))
        self.assertContains(response, "El historial clínico y los PDF están disponibles")
        self.assertNotContains(response, "Detalle clínico reservado")

    def test_clinical_history_search_by_name_and_content(self):
        ClinicalRecord.objects.create(patient=self.patient, evaluation="Dolor de hombro", session_notes="Movilidad reducida")
        ClinicalHistory.objects.create(patient=self.patient, symptoms="Molestia en el cuello", physiotherapy_diagnosis="Limitación cervical")
        self.client.force_login(self.physio)
        response = self.client.get(reverse("clinical_records"), {"q": "Ana", "scope": "name"})
        self.assertContains(response, "Dolor de hombro")
        response = self.client.get(reverse("clinical_records"), {"q": "Movilidad", "scope": "history"})
        self.assertContains(response, "Ana Pérez")
        response = self.client.get(reverse("clinical_records"), {"q": "cervical", "scope": "history"})
        self.assertContains(response, "Limitación cervical")
        self.client.force_login(self.frontdesk)
        self.assertEqual(self.client.get(reverse("clinical_records")).status_code, 403)

    def test_patient_photo_upload_and_private_delivery(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x00"
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            self.client.force_login(self.frontdesk)
            response = self.client.post(reverse("patient_edit", args=[self.patient.pk]), {"first_name": "Ana", "last_name": "Pérez", "phone": "", "email": "", "photo": SimpleUploadedFile("ana.png", png, content_type="image/png")})
            self.assertEqual(response.status_code, 302)
            response = self.client.get(reverse("patient_photo", args=[self.patient.pk]))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "image/png")
            self.assertEqual(response["Cache-Control"], "private, no-store")
            b"".join(response.streaming_content)
            response.close()

    def test_invalid_patient_photo_is_rejected(self):
        self.client.force_login(self.frontdesk)
        response = self.client.post(reverse("patient_edit", args=[self.patient.pk]), {"first_name": "Ana", "last_name": "Pérez", "phone": "", "email": "", "photo": SimpleUploadedFile("fake.png", b"not an image", content_type="image/png")})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "imagen JPG, PNG o WebP válida")
        self.patient.refresh_from_db()
        self.assertFalse(self.patient.photo)

    def test_clinical_pdf_upload_download_and_role_protection(self):
        pdf = b"%PDF-1.4\nclinical report\n%%EOF"
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            self.client.force_login(self.physio)
            response = self.client.post(reverse("patient_document_upload", args=[self.patient.pk]), {"title": "Evaluación inicial", "file": SimpleUploadedFile("report.pdf", pdf, content_type="application/pdf")})
            self.assertRedirects(response, reverse("patient_detail", args=[self.patient.pk]))
            document = PatientDocument.objects.get()
            response = self.client.get(reverse("patient_document_download", args=[document.pk]))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "application/pdf")
            self.assertIn("attachment", response["Content-Disposition"])
            self.assertEqual(b"".join(response.streaming_content), pdf)
            self.client.force_login(self.frontdesk)
            self.assertEqual(self.client.get(reverse("patient_document_download", args=[document.pk])).status_code, 403)

    def test_non_pdf_upload_is_rejected(self):
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            self.client.force_login(self.physio)
            response = self.client.post(reverse("patient_document_upload", args=[self.patient.pk]), {"title": "Archivo inválido", "file": SimpleUploadedFile("report.pdf", b"not a pdf", content_type="application/pdf")})
            self.assertEqual(response.status_code, 302)
            self.assertEqual(PatientDocument.objects.count(), 0)
            self.assertContains(self.client.get(reverse("patient_detail", args=[self.patient.pk])), "no parece ser un PDF válido")

    def test_unassigned_user_cannot_access_dashboard_or_modules(self):
        unassigned = User.objects.create_user("newuser", password="secret")
        self.client.force_login(unassigned)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("patients")).status_code, 403)

    def test_clinical_records_are_restricted_to_clinicians(self):
        self.client.force_login(self.frontdesk)
        response = self.client.get(reverse("clinical_record_new", args=[self.patient.pk]))
        self.assertEqual(response.status_code, 403)
        self.client.force_login(self.physio)
        response = self.client.post(reverse("clinical_record_new", args=[self.patient.pk]), {"record_date": timezone.localdate().isoformat(), "evaluation": "Movilidad limitada", "prescribed_exercise": "Flexión de codo", "session_notes": "Primera sesión"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ClinicalRecord.objects.get().therapist, self.physio)

    def test_session_tracks_treatment_changes_and_discharge(self):
        self.client.force_login(self.physio)
        response = self.client.post(reverse("clinical_record_new", args=[self.patient.pk]), {
            "record_date": timezone.localdate().isoformat(), "evaluation": "Mejoría del movimiento", "prescribed_exercise": "Fortalecimiento",
            "session_notes": "Toleró bien", "treatment_adjustments": "Aumentar resistencia", "daily_function": "Mejor autonomía",
            "is_discharge": "on", "discharge_recommendations": "Continuar ejercicios en casa",
        })
        self.assertEqual(response.status_code, 302)
        record = ClinicalRecord.objects.get()
        self.assertTrue(record.is_discharge)
        self.assertEqual(record.discharge_recommendations, "Continuar ejercicios en casa")

    def test_exercise_assignment_and_progress(self):
        self.client.force_login(self.physio)
        response = self.client.post(reverse("exercise_new", args=[self.patient.pk]), {"name": "Flexión de codo", "instructions": "Sin dolor", "repetitions": 10, "sets": 3, "active": "on"})
        self.assertEqual(response.status_code, 302)
        exercise = TherapyExercise.objects.get()
        response = self.client.post(reverse("exercise_progress", args=[exercise.pk]), {"completed_repetitions": 8, "notes": "Buena tolerancia"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ExerciseProgress.objects.get().completed_repetitions, 8)

    def test_appointment_creation_conflict_and_reschedule(self):
        self.client.force_login(self.frontdesk)
        slot = next_weekday_at()
        data = {"patient": self.patient.pk, "starts_at": slot.strftime("%Y-%m-%dT%H:%M"), "reason": "Evaluación"}
        response = self.client.post(reverse("appointment_new"), data)
        self.assertEqual(response.status_code, 302)
        appointment = Appointment.objects.get()
        self.assertEqual(appointment.status, "pending")
        self.assertEqual(appointment.created_by, self.frontdesk)
        response = self.client.post(reverse("appointment_new"), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "horario ya está ocupado")
        new_slot = next_weekday_at(hour=11)
        response = self.client.post(reverse("appointment_edit", args=[appointment.pk]), {**data, "starts_at": new_slot.strftime("%Y-%m-%dT%H:%M")})
        self.assertEqual(response.status_code, 302)
        appointment.refresh_from_db()
        self.assertEqual(timezone.localtime(appointment.starts_at).hour, 11)
        self.client.post(reverse("appointment_status", args=[appointment.pk, "confirmed"]))
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, "confirmed")

    def test_appointment_outside_configured_schedule_is_rejected(self):
        self.client.force_login(self.frontdesk)
        slot = next_weekday_at(hour=7)
        response = self.client.post(reverse("appointment_new"), {"patient": self.patient.pk, "starts_at": slot.strftime("%Y-%m-%dT%H:%M"), "reason": "Consulta"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "bloque de 30 minutos")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", DEFAULT_FROM_EMAIL="g3r4ld1n312377@gmail.com")
    def test_confirmed_appointment_sends_branded_email_to_patient(self):
        self.patient.email = "ana@example.com"
        self.patient.save(update_fields=["email"])
        appointment = Appointment.objects.create(patient=self.patient, therapist=self.physio, starts_at=next_weekday_at(), status="pending")
        self.client.force_login(self.admin)
        response = self.client.post(reverse("appointment_status", args=[appointment.pk, "confirmed"]))
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, "confirmed")
        notification = StaffNotification.objects.get(appointment=appointment, recipient=self.physio)
        self.client.force_login(self.physio)
        dashboard = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard, "Cita confirmada")
        self.client.post(reverse("notification_read", args=[notification.pk]))
        notification.refresh_from_db()
        self.assertIsNotNone(notification.read_at)
        self.assertEqual(len(mail.outbox), 1)
        sent = mail.outbox[0]
        self.assertEqual(sent.from_email, "g3r4ld1n312377@gmail.com")
        self.assertEqual(sent.to, ["ana@example.com"])
        self.assertIn("confirmada", sent.subject.lower())
        self.assertIn("text/html", [content_type for _, content_type in sent.alternatives])
        self.assertIn("FIMED", sent.alternatives[0][0])

    def test_appointment_cancellation_is_post_only(self):
        appointment = Appointment.objects.create(patient=self.patient, starts_at=next_weekday_at(), status="confirmed")
        self.client.force_login(self.frontdesk)
        response = self.client.post(reverse("appointment_status", args=[appointment.pk, "cancelled"]))
        self.assertRedirects(response, reverse("appointments"))
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, "cancelled")
        self.assertEqual(self.client.get(reverse("appointment_status", args=[appointment.pk, "cancelled"])).status_code, 405)

    def test_dashboard_shows_patient_compliance_and_exercise_videos(self):
        second_patient = Patient.objects.create(first_name="Luis", last_name="Vargas")
        third_patient = Patient.objects.create(first_name="Elena", last_name="Ríos")
        past = timezone.now() - timedelta(days=3)
        for _ in range(4):
            Appointment.objects.create(patient=self.patient, starts_at=past, status="attended")
        Appointment.objects.create(patient=self.patient, starts_at=past, status="missed")
        for _ in range(3):
            Appointment.objects.create(patient=second_patient, starts_at=past, status="attended")
        for _ in range(2):
            Appointment.objects.create(patient=second_patient, starts_at=past, status="missed")
        Appointment.objects.create(patient=third_patient, starts_at=past, status="confirmed")
        self.client.force_login(self.physio)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["compliant_patient_count"], 1)
        self.assertEqual(response.context["tracked_patient_count"], 2)
        self.assertEqual(response.context["compliance_rate"], 50)
        self.assertEqual(response.context["session_attendance_rate"], 70)
        self.assertContains(response, "Videos de ejercicios")
        self.assertContains(response, "YEDYtEcKe8Y")

    def test_attendance_can_only_be_recorded_after_a_confirmed_appointment(self):
        past = timezone.now() - timedelta(days=1)
        appointment = Appointment.objects.create(patient=self.patient, starts_at=past, status="confirmed")
        self.client.force_login(self.frontdesk)
        response = self.client.post(reverse("appointment_status", args=[appointment.pk, "attended"]))
        self.assertRedirects(response, reverse("appointments"))
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, "attended")
        appointment.status = "pending"
        appointment.save(update_fields=["status"])
        response = self.client.post(reverse("appointment_status", args=[appointment.pk, "attended"]))
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, "pending")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", DEFAULT_FROM_EMAIL="fimed@example.com")
    def test_eligible_appointment_creates_private_video_room_and_emails_patient(self):
        patient = Patient.objects.create(first_name="Elena", last_name="Video", email="elena@example.com", birth_date=date(1990, 5, 12))
        ClinicalHistory.objects.create(patient=patient, informed_consent=True, telehealth_authorized=True, telehealth_authorized_by=self.physio, telehealth_authorized_at=timezone.now())
        ClinicalRecord.objects.create(patient=patient, therapist=self.physio, evaluation="Evaluacion inicial")
        appointment = Appointment.objects.create(patient=patient, therapist=self.physio, starts_at=next_weekday_at(), status="confirmed")
        self.client.force_login(self.physio)
        response = self.client.post(reverse("video_session_start", args=[appointment.pk]))
        room = VideoCallSession.objects.get(appointment=appointment)
        self.assertRedirects(response, reverse("video_call_host", args=[room.pk]))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [patient.email])
        patient_link = reverse("video_call_patient", args=[room.token])
        self.assertIn(str(room.token), mail.outbox[0].body)
        host_page = self.client.get(reverse("video_call_host", args=[room.pk]))
        self.assertContains(host_page, "remoteVideo")
        self.assertContains(host_page, patient_link)
        patient_client = self.client_class()
        patient_page = patient_client.get(patient_link)
        self.assertEqual(patient_page.status_code, 200)
        self.assertContains(patient_page, "Activar camara y unirse")

    def test_video_call_requires_adult_evaluation_and_therapist_authorization(self):
        patient = Patient.objects.create(first_name="Elena", last_name="Pendiente", email="elena@example.com", birth_date=date(1990, 5, 12))
        appointment = Appointment.objects.create(patient=patient, therapist=self.physio, starts_at=next_weekday_at(), status="confirmed")
        self.client.force_login(self.physio)
        response = self.client.post(reverse("video_session_start", args=[appointment.pk]))
        self.assertRedirects(response, reverse("appointments"))
        self.assertFalse(VideoCallSession.objects.filter(appointment=appointment).exists())

    def test_video_signals_are_restricted_to_room_participants(self):
        patient = Patient.objects.create(first_name="Elena", last_name="Senales", email="elena@example.com", birth_date=date(1990, 5, 12))
        appointment = Appointment.objects.create(patient=patient, therapist=self.physio, starts_at=next_weekday_at(), status="confirmed")
        room = VideoCallSession.objects.create(appointment=appointment, expires_at=timezone.now() + timedelta(hours=2))
        patient_client = self.client_class()
        patient_client.get(reverse("video_call_patient", args=[room.token]))
        signal_url = reverse("video_signal_exchange", args=[room.pk])
        response = patient_client.post(signal_url, data='{"kind":"offer","payload":{"type":"offer","sdp":"demo"}}', content_type="application/json")
        self.assertEqual(response.status_code, 201)
        response = patient_client.post(signal_url, data='{"kind":"record-consent","payload":{"consent":true}}', content_type="application/json")
        self.assertEqual(response.status_code, 201)
        self.client.force_login(self.physio)
        poll = self.client.get(signal_url)
        self.assertEqual(poll.status_code, 200)
        self.assertEqual([signal["kind"] for signal in poll.json()["signals"]], ["offer", "record-consent"])
        stranger = self.client_class()
        self.assertEqual(stranger.get(signal_url).status_code, 403)

    def test_pose_is_restricted_to_clinicians(self):
        self.client.force_login(self.frontdesk)
        self.assertEqual(self.client.get(reverse("pose_analysis")).status_code, 403)
        self.client.force_login(self.physio)
        response = self.client.get(reverse("pose_analysis"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="record"')
        self.assertContains(response, 'id="stopRecord"')
        self.assertContains(response, "new MediaRecorder")

    def test_assistant_checks_availability_and_creates_appointments(self):
        self.client.force_login(self.frontdesk)
        slot = next_weekday_at()
        stamp = slot.strftime("%Y-%m-%d %H:%M")
        response = self.client.post(reverse("assistant"), {"message": f"disponibilidad {stamp}"})
        self.assertContains(response, "Ese horario está disponible")
        response = self.client.post(reverse("assistant"), {"message": f"agendar Ana Pérez {stamp}"})
        self.assertContains(response, "Cita confirmada")
        self.assertEqual(Appointment.objects.count(), 1)
        response = self.client.post(reverse("assistant"), {"message": "cancelar 1"})
        self.assertContains(response, "cancelada")
        self.assertEqual(Appointment.objects.get().status, "cancelled")

    def test_assistant_is_restricted_to_administration(self):
        self.client.force_login(self.physio)
        self.assertEqual(self.client.get(reverse("assistant")).status_code, 403)

    def test_assistant_can_request_then_confirm_an_appointment(self):
        self.client.force_login(self.frontdesk)
        stamp = next_weekday_at().strftime("%Y-%m-%d %H:%M")
        response = self.client.post(reverse("assistant"), {"message": f"solicitar Ana Pérez {stamp}"})
        self.assertContains(response, "pendiente de confirmación")
        appointment = Appointment.objects.get()
        self.assertEqual(appointment.status, "pending")
        response = self.client.post(reverse("assistant"), {"message": f"confirmar {appointment.pk}"})
        self.assertContains(response, "confirmada")
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, "confirmed")

    def test_floating_assistant_endpoint_returns_json(self):
        self.client.force_login(self.frontdesk)
        response = self.client.post(reverse("assistant_message"), {"message": "¿Cuál es el horario de atención?"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("La atención es", response.json()["reply"])


    def test_administrator_can_create_user_with_role_and_reset_password(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("user_roles"), {
            "action": "create", "username": "newstaff", "first_name": "Nuevo", "last_name": "Usuario",
            "email": "newstaff@example.com", "role": "administrative", "password": "Temporal123!",
        })
        self.assertRedirects(response, reverse("user_roles"))
        user = User.objects.get(username="newstaff")
        self.assertTrue(user.check_password("Temporal123!"))
        self.assertTrue(user.groups.filter(name="Personal administrativo").exists())
        response = self.client.post(reverse("user_roles"), {
            "action": "password", "user_id": user.pk, "password": "Cambio456!",
        })
        user.refresh_from_db()
        self.assertTrue(user.check_password("Cambio456!"))

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_user_can_reset_password_with_email_code(self):
        self.physio.email = "physio@example.com"
        self.physio.save(update_fields=["email"])
        response = self.client.post(reverse("password_code_request"), {"email": self.physio.email})
        self.assertRedirects(response, reverse("password_code_request"))
        self.assertEqual(len(mail.outbox), 1)
        code = re.search(r"(\d{6})", mail.outbox[0].body).group(1)
        response = self.client.post(reverse("password_code_verify"), {
            "code": code, "password": "Changed789!", "password_confirm": "Changed789!",
        })
        self.assertRedirects(response, reverse("login"))
        self.physio.refresh_from_db()
        self.assertTrue(self.physio.check_password("Changed789!"))

    def test_administrator_can_assign_roles(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("user_roles"), {"user_id": self.frontdesk.pk, "role": "physiotherapist"})
        self.assertRedirects(response, reverse("user_roles"))
        self.assertQuerySetEqual(self.frontdesk.groups.all(), ["Fisioterapeuta"], transform=str)
