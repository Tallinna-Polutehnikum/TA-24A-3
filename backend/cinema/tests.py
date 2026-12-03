import json
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db.models import PROTECT
from django.db.models.deletion import ProtectedError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    BookedSeat,
    Booking,
    Cinema,
    CinemaHall,
    Genre,
    Movie,
    MovieGenre,
    Payment,
    Review,
    Screening,
    Seat,
    User,
)


class CinemaModelTests(SimpleTestCase):
    def test_models_use_big_auto_fields(self):
        models = (
            User, Cinema, CinemaHall, Seat, Movie, Genre, Screening,
            Booking, BookedSeat, Payment, Review, MovieGenre,
        )

        self.assertTrue(all(model._meta.pk.get_internal_type() == 'BigAutoField' for model in models))

    def test_movie_string_and_url_validation(self):
        movie = Movie(title='Test Movie', poster_url='not-a-url')

        self.assertEqual(str(movie), 'Test Movie')
        self.assertTrue(movie.is_active)
        with self.assertRaises(ValidationError):
            movie.full_clean()

    def test_booking_history_relations_protect_referenced_records(self):
        protected_relations = (
            (Screening, 'movie'),
            (Screening, 'hall'),
            (Booking, 'user'),
            (Booking, 'screening'),
            (BookedSeat, 'seat'),
            (Payment, 'booking'),
        )

        for model, field_name in protected_relations:
            with self.subTest(model=model.__name__, field=field_name):
                self.assertIs(
                    model._meta.get_field(field_name).remote_field.on_delete,
                    PROTECT,
                )


class HealthViewTests(SimpleTestCase):
    def test_health_endpoint_returns_app_status(self):
        response = self.client.get(reverse('cinema:health'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            'app': 'cinema',
            'status': 'ok',
        })


class DatabaseConstraintTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cinema = Cinema.objects.create(
            name='Constraint Cinema',
            street_address='Constraint Street 1',
            city='Tallinn',
            postal_code='10111',
            country='Eesti',
        )
        cls.hall = CinemaHall.objects.create(
            cinema=cls.cinema,
            name='Constraint Hall',
            screen_type='2D',
            capacity=2,
        )
        cls.movie = Movie.objects.create(
            title='Constraint Movie',
            duration=100,
            language='eesti',
        )
        cls.screening = Screening.objects.create(
            movie=cls.movie,
            hall=cls.hall,
            start_time='2026-10-13T12:00:00Z',
            end_time='2026-10-13T13:40:00Z',
            base_price='12.50',
        )
        cls.user = User.objects.create(
            username='constraint-user',
            first_name='Constraint',
            last_name='User',
            phone_number='5550000',
            email='constraint@example.com',
            password_hash='test-hash',
        )
        cls.seat = Seat.objects.create(hall=cls.hall, row='A', number=1)

    def test_seat_cannot_be_booked_twice_for_one_screening(self):
        first_booking = Booking.objects.create(
            user=self.user,
            screening=self.screening,
            total='12.50',
        )
        second_booking = Booking.objects.create(
            user=self.user,
            screening=self.screening,
            total='12.50',
        )
        BookedSeat.objects.create(
            booking=first_booking,
            screening=self.screening,
            seat=self.seat,
            price='12.50',
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                BookedSeat.objects.create(
                    booking=second_booking,
                    screening=self.screening,
                    seat=self.seat,
                    price='12.50',
                )

    def test_screening_end_must_be_after_start(self):
        for end_time in ('2026-10-13T12:00:00Z', '2026-10-13T11:59:00Z'):
            with self.subTest(end_time=end_time):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        Screening.objects.create(
                            movie=self.movie,
                            hall=self.hall,
                            start_time='2026-10-13T12:00:00Z',
                            end_time=end_time,
                            base_price='12.50',
                        )

    def test_hall_cannot_have_duplicate_seats(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Seat.objects.create(hall=self.hall, row='A', number=1)


class DemoSeederTests(TestCase):
    def test_seed_demo_creates_expected_data_and_movie_genres(self):
        call_command('seed_demo')

        expected_counts = (
            (User, 40),
            (Cinema, 3),
            (CinemaHall, 9),
            (Seat, 864),
            (Movie, 20),
            (Genre, 10),
            (Screening, 120),
            (Booking, 120),
            (Payment, 120),
            (Review, 60),
        )
        for model, expected_count in expected_counts:
            with self.subTest(model=model.__name__):
                self.assertEqual(model.objects.count(), expected_count)

        self.assertTrue(MovieGenre.objects.exists())
        self.assertEqual(
            MovieGenre.objects.values('movie_id').distinct().count(),
            Movie.objects.count(),
        )


class CatalogueEndpointTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cinema = Cinema.objects.create(
            name='Test Cinema',
            street_address='Main Street 1',
            city='Tallinn',
            postal_code='10111',
            country='Eesti',
        )
        cls.hall = CinemaHall.objects.create(
            cinema=cls.cinema,
            name='Hall 1',
            screen_type='2D',
            capacity=100,
        )
        cls.movie = Movie.objects.create(
            title='Test Movie',
            duration=100,
            language='eesti',
            is_featured=True,
        )
        cls.genre = Genre.objects.create(name='Draama')
        MovieGenre.objects.create(movie=cls.movie, genre=cls.genre)
        cls.screening = Screening.objects.create(
            movie=cls.movie,
            hall=cls.hall,
            start_time='2026-10-13T12:00:00Z',
            end_time='2026-10-13T13:40:00Z',
            base_price='12.50',
        )

    def test_movie_list_includes_genres(self):
        response = self.client.get(reverse('cinema:movies'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['results'][0]['genres'], [
            {'id': self.genre.id, 'name': 'Draama'},
        ])

    def test_cinema_hall_and_screening_lists_include_public_fields(self):
        cinema_response = self.client.get(reverse('cinema:cinemas'))
        hall_response = self.client.get(reverse('cinema:halls'))
        screening_response = self.client.get(reverse('cinema:screenings'))

        self.assertEqual(cinema_response.status_code, 200)
        self.assertEqual(cinema_response.json()['results'][0]['name'], 'Test Cinema')
        self.assertEqual(hall_response.status_code, 200)
        self.assertEqual(hall_response.json()['results'][0]['cinema_name'], 'Test Cinema')
        self.assertEqual(screening_response.status_code, 200)
        self.assertEqual(
            screening_response.json()['results'][0]['movie_title'],
            'Test Movie',
        )
        self.assertEqual(
            screening_response.json()['results'][0]['base_price'],
            '12.50',
        )
        self.assertEqual(
            screening_response.json()['results'][0]['screen_type'],
            '2D',
        )
        self.assertEqual(
            screening_response.json()['results'][0]['screen_type'],
            '2D',
        )

    def test_detail_endpoints_return_the_requested_resources(self):
        responses = (
            self.client.get(reverse('cinema:movie-detail', args=[self.movie.id])),
            self.client.get(reverse('cinema:cinema-detail', args=[self.cinema.id])),
            self.client.get(reverse('cinema:hall-detail', args=[self.hall.id])),
            self.client.get(
                reverse('cinema:screening-detail', args=[self.screening.id]),
            ),
        )

        self.assertTrue(all(response.status_code == 200 for response in responses))
        self.assertEqual(responses[0].json()['title'], 'Test Movie')
        self.assertEqual(responses[1].json()['name'], 'Test Cinema')
        self.assertEqual(responses[2].json()['cinema_name'], 'Test Cinema')
        self.assertEqual(responses[3].json()['movie_title'], 'Test Movie')

    def test_detail_endpoint_returns_404_for_unknown_movie(self):
        response = self.client.get(
            reverse('cinema:movie-detail', args=[self.movie.id + 1]),
        )

        self.assertEqual(response.status_code, 404)

    def test_inactive_movies_are_hidden_from_the_catalogue(self):
        self.movie.is_active = False
        self.movie.save(update_fields=('is_active',))

        list_response = self.client.get(reverse('cinema:movies'))
        detail_response = self.client.get(
            reverse('cinema:movie-detail', args=[self.movie.id]),
        )

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.json()['results'], [])
        self.assertEqual(detail_response.status_code, 404)

    def test_catalogue_endpoints_reject_write_requests(self):
        response = self.client.post(reverse('cinema:movies'))

        self.assertEqual(response.status_code, 405)


class BookingCancellationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cinema = Cinema.objects.create(
            name='Booking Cinema',
            street_address='Booking Street 1',
            city='Tallinn',
            postal_code='10111',
            country='Eesti',
        )
        cls.hall = CinemaHall.objects.create(
            cinema=cls.cinema,
            name='Booking Hall',
            screen_type='2D',
            capacity=1,
        )
        cls.movie = Movie.objects.create(
            title='Booking Movie',
            duration=100,
            language='eesti',
        )
        cls.screening = Screening.objects.create(
            movie=cls.movie,
            hall=cls.hall,
            start_time='2026-10-14T12:00:00Z',
            end_time='2026-10-14T13:40:00Z',
            base_price='12.50',
        )
        cls.user = User.objects.create(
            username='booking-user',
            first_name='Booking',
            last_name='User',
            phone_number='5550000',
            email='booking@example.com',
            password_hash='test-hash',
        )
        cls.seat = Seat.objects.create(
            hall=cls.hall,
            row='C',
            number=5,
        )

    def test_cancelling_booking_releases_its_seats(self):
        booking = Booking.objects.create(
            user=self.user,
            screening=self.screening,
            total='12.50',
        )
        BookedSeat.objects.create(
            booking=booking,
            screening=self.screening,
            seat=self.seat,
            price='12.50',
        )

        booking.cancel()

        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertFalse(
            BookedSeat.objects.filter(
                screening=self.screening,
                seat=self.seat,
            ).exists(),
        )

        replacement = Booking.objects.create(
            user=self.user,
            screening=self.screening,
            total='12.50',
        )
        BookedSeat.objects.create(
            booking=replacement,
            screening=self.screening,
            seat=self.seat,
            price='12.50',
        )

    def test_payment_history_protects_related_records_from_deletion(self):
        booking = Booking.objects.create(
            user=self.user,
            screening=self.screening,
            total='12.50',
        )
        BookedSeat.objects.create(
            booking=booking,
            screening=self.screening,
            seat=self.seat,
            price='12.50',
        )
        payment = Payment.objects.create(
            booking=booking,
            amount='12.50',
            method='card',
            status='paid',
        )
        records = (
            self.movie,
            self.hall,
            self.user,
            self.screening,
            self.seat,
            booking,
        )

        for record in records:
            with self.subTest(record=record):
                with self.assertRaises(ProtectedError):
                    record.delete()
                self.assertTrue(Payment.objects.filter(pk=payment.pk).exists())

    def test_booking_status_has_only_defined_choices(self):
        self.assertEqual(
            set(Booking.Status.values),
            {'ootel', 'kinnitatud', 't\u00fchistatud'},
        )
        invalid_booking = Booking(
            user=self.user,
            screening=self.screening,
            status='invalid',
            total='12.50',
        )
        with self.assertRaises(ValidationError):
            invalid_booking.full_clean()


class BookingEndpointTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cinema = Cinema.objects.create(
            name='Seat Selection Cinema',
            street_address='Seat Street 1',
            city='Tallinn',
            postal_code='10111',
            country='Eesti',
        )
        cls.hall = CinemaHall.objects.create(
            cinema=cls.cinema,
            name='Seat Selection Hall',
            screen_type='2D',
            capacity=2,
        )
        cls.movie = Movie.objects.create(title='Seat Selection Movie')
        cls.screening = Screening.objects.create(
            movie=cls.movie,
            hall=cls.hall,
            start_time=timezone.now() + timedelta(days=1),
            end_time=timezone.now() + timedelta(days=1, minutes=100),
            base_price='12.50',
        )
        cls.seats = [
            Seat.objects.create(hall=cls.hall, row='A', number=number)
            for number in (1, 2)
        ]

    def booking_payload(self, seat_ids):
        return {
            'screening_id': self.screening.id,
            'seat_ids': seat_ids,
            'first_name': 'Test',
            'last_name': 'Customer',
            'phone_number': '+372 5550000',
            'email': 'customer@example.com',
        }

    def test_screening_seats_include_live_availability(self):
        booking = Booking.objects.create(
            user=User.objects.create(
                username='existing-customer',
                first_name='Existing',
                last_name='Customer',
                phone_number='5550000',
                email='existing@example.com',
                password_hash='test-hash',
            ),
            screening=self.screening,
            total='12.50',
        )
        BookedSeat.objects.create(
            booking=booking,
            screening=self.screening,
            seat=self.seats[0],
            price='12.50',
        )

        response = self.client.get(
            reverse('cinema:screening-seats', args=[self.screening.id]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()['seats'],
            [
                {'id': self.seats[0].id, 'row': 'A', 'number': 1, 'available': False},
                {'id': self.seats[1].id, 'row': 'A', 'number': 2, 'available': True},
            ],
        )

    def test_booking_creates_guest_user_and_reserves_selected_seats(self):
        response = self.client.post(
            reverse('cinema:create-booking'),
            data=json.dumps(self.booking_payload([seat.id for seat in self.seats])),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 201)
        booking = Booking.objects.get(pk=response.json()['booking_id'])
        self.assertEqual(booking.total, Decimal('25.00'))
        self.assertEqual(booking.booked_seats.count(), 2)
        self.assertEqual(booking.user.email, 'customer@example.com')

    def test_booking_rejects_an_already_reserved_seat(self):
        existing_booking = Booking.objects.create(
            user=User.objects.create(
                username='existing-customer',
                first_name='Existing',
                last_name='Customer',
                phone_number='5550000',
                email='existing@example.com',
                password_hash='test-hash',
            ),
            screening=self.screening,
            total='12.50',
        )
        BookedSeat.objects.create(
            booking=existing_booking,
            screening=self.screening,
            seat=self.seats[0],
            price='12.50',
        )

        response = self.client.post(
            reverse('cinema:create-booking'),
            data=json.dumps(self.booking_payload([self.seats[0].id])),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(Booking.objects.count(), 1)

    def test_booking_rejects_seats_from_another_hall(self):
        other_hall = CinemaHall.objects.create(
            cinema=self.cinema,
            name='Other Hall',
            screen_type='2D',
            capacity=1,
        )
        other_seat = Seat.objects.create(hall=other_hall, row='A', number=1)

        response = self.client.post(
            reverse('cinema:create-booking'),
            data=json.dumps(self.booking_payload([other_seat.id])),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Booking.objects.count(), 0)
