import threading
from datetime import time
from unittest import skipUnless

from django.db import connection, connections
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from apps.bookings.models import Booking
from apps.bookings.services import BookingConflict, create_booking
from apps.catalog.models import Resource, Service
from apps.tenancy.models import Branch
from apps.workforce.models import WorkingHours

from .utils import BookingScenarioMixin, local_dt


class ResourceScenarioMixin(BookingScenarioMixin):
    def build_resources(self, quantity=1):
        self.build_scenario()
        self.other_worker = self.add_worker()
        self.resource = Resource.objects.create(
            company=self.company, branch=self.branch, name="Láser", quantity=quantity,
        )
        self.service.resources.add(self.resource)

    def labels(self, **overrides):
        response = self.availability(**overrides)
        self.assertEqual(response.status_code, 200, response.data)
        return [slot["label"] for slot in response.data["slots"]]


class BookingResourceTests(ResourceScenarioMixin, TestCase):
    def setUp(self):
        self.build_resources()
        self.other = str(self.other_worker.id)

    def test_same_resource_cannot_be_used_by_two_workers_at_once(self):
        self.assertEqual(self.create_booking().status_code, 201)

        response = self.create_booking(worker=self.other)

        self.assertEqual(response.status_code, 409)
        self.assertIn("Láser", str(response.data["detail"]))
        self.assertEqual(Booking.objects.count(), 1)

    def test_availability_hides_slots_without_a_free_resource(self):
        self.create_booking()

        labels = self.labels(worker=self.other)

        for busy in ("09:45", "10:00", "10:15"):
            self.assertNotIn(busy, labels)
        self.assertIn("09:30", labels)
        self.assertIn("10:30", labels)

    def test_another_service_sharing_the_resource_also_conflicts(self):
        facial = Service.objects.create(company=self.company, name="Facial", duration_minutes=60)
        facial.resources.add(self.resource)
        self.create_booking()

        response = self.create_booking(
            local_dt(self.day, 9, 30), worker=self.other, service=str(facial.id),
        )

        self.assertEqual(response.status_code, 409)

    def test_service_without_the_resource_is_not_affected(self):
        massage = Service.objects.create(company=self.company, name="Masaje", duration_minutes=30)
        self.create_booking()

        response = self.create_booking(worker=self.other, service=str(massage.id))

        self.assertEqual(response.status_code, 201, response.data)

    def test_every_required_resource_must_be_free(self):
        room = Resource.objects.create(company=self.company, branch=self.branch, name="Cabina")
        massage = Service.objects.create(company=self.company, name="Masaje", duration_minutes=30)
        massage.resources.add(room)
        self.service.resources.add(room)
        self.create_booking(service=str(massage.id))

        response = self.create_booking(worker=self.other)

        self.assertEqual(response.status_code, 409)
        self.assertIn("Cabina", str(response.data["detail"]))

    def test_quantity_counts_simultaneous_use_only(self):
        self.resource.quantity = 2
        self.resource.save()
        long_service = Service.objects.create(company=self.company, name="Largo", duration_minutes=60)
        long_service.resources.add(self.resource)
        self.create_booking(local_dt(self.day, 10))
        self.create_booking(local_dt(self.day, 10, 30))

        # Two bookings overlap 10:00-11:00, but never at the same instant.
        response = self.create_booking(worker=self.other, service=str(long_service.id))
        self.assertEqual(response.status_code, 201, response.data)

        third = self.add_worker("Carla")
        self.assertEqual(self.create_booking(worker=str(third.id)).status_code, 409)

    def test_buffers_keep_the_resource_busy(self):
        self.service.buffer_after_minutes = 15
        self.service.save()
        self.create_booking()

        self.assertNotIn("10:30", self.labels(worker=self.other))
        self.assertIn("10:45", self.labels(worker=self.other))

    def test_canceled_booking_releases_the_resource(self):
        booking = self.create_booking().data
        self.client.post(f"/api/v1/bookings/{booking['id']}/cancel/", {}, format="json")

        self.assertEqual(self.create_booking(worker=self.other).status_code, 201)

    def test_out_of_service_and_inactive_resources(self):
        self.resource.quantity = 0
        self.resource.save()
        self.assertEqual(self.labels(), [])
        self.assertEqual(self.create_booking().status_code, 409)

        self.resource.active = False
        self.resource.save()
        self.assertEqual(self.create_booking().status_code, 201)

    def test_resource_of_another_branch_does_not_apply(self):
        north = Branch.objects.create(company=self.company, name="Norte", code="NORTE")
        self.other_worker.branches.add(north)
        WorkingHours.objects.create(
            company=self.company, worker=self.other_worker, branch=north,
            weekday=self.day.weekday(), start_time=time(9), end_time=time(13),
        )
        self.create_booking()

        response = self.create_booking(worker=self.other, branch=str(north.id))

        self.assertEqual(response.status_code, 201, response.data)

    def test_reschedule_checks_the_resource_but_ignores_the_booking_itself(self):
        self.create_booking()
        moved = self.create_booking(local_dt(self.day, 11), worker=self.other).data
        url = f"/api/v1/bookings/{moved['id']}/reschedule/"

        conflict = self.client.post(
            url, {"start_at": local_dt(self.day, 10).isoformat()}, format="json",
        )
        self.assertEqual(conflict.status_code, 409)
        self.assertIn("Láser", str(conflict.data["detail"]))

        shifted = self.client.post(
            url, {"start_at": local_dt(self.day, 11, 15).isoformat()}, format="json",
        )
        self.assertEqual(shifted.status_code, 200, shifted.data)

    def test_recurring_series_is_rejected_whole(self):
        self.create_booking()
        response = self.client.post(
            "/api/v1/bookings/recurring/",
            self.booking_payload(worker=self.other, interval_weeks=1, occurrence_count=2),
            format="json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(Booking.objects.count(), 1)

    def test_public_portal_respects_resources_without_naming_them(self):
        self.create_booking()
        public = APIClient()
        base = f"/api/v1/public/{self.company.slug}/"
        slots = public.get(f"{base}availability/", {
            "branch": str(self.branch.id), "service": str(self.service.id),
            "worker": self.other, "date": self.day.isoformat(),
        })
        self.assertNotIn("10:00", [slot["label"] for slot in slots.data["slots"]])

        response = public.post(f"{base}bookings/", {
            "branch": str(self.branch.id), "service": str(self.service.id),
            "worker": self.other, "start_at": local_dt(self.day, 10).isoformat(),
            "first_name": "María", "email": "maria@example.com", "consent": True,
        }, format="json")

        self.assertEqual(response.status_code, 409)
        self.assertNotIn("Láser", str(response.data))


@skipUnless(connection.vendor == "postgresql", "Los bloqueos por fila requieren PostgreSQL.")
class BookingResourceConcurrencyTests(ResourceScenarioMixin, TransactionTestCase):
    def test_simultaneous_requests_take_the_last_unit_once(self):
        self.build_resources()
        barrier = threading.Barrier(2)
        results = []

        def book(worker):
            try:
                barrier.wait(timeout=10)
                create_booking(
                    company=self.company, branch=self.branch, service=self.service,
                    worker=worker, customer=self.customer, start_at=local_dt(self.day, 10),
                )
                results.append("created")
            except BookingConflict:
                results.append("conflict")
            finally:
                connections.close_all()

        threads = [
            threading.Thread(target=book, args=(worker,))
            for worker in (self.worker, self.other_worker)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(sorted(results), ["conflict", "created"])
        self.assertEqual(Booking.objects.count(), 1)
