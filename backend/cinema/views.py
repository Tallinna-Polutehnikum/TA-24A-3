import json
from uuid import uuid4

from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_safe

from .models import (
    BookedSeat,
    Booking,
    Cinema,
    CinemaHall,
    Movie,
    Screening,
    Seat,
    User,
)


def health(request):
    return JsonResponse({
        'app': 'cinema',
        'status': 'ok',
    })


def _movie_data(movie):
    return {
        'id': movie.id,
        'title': movie.title,
        'description': movie.description,
        'duration': movie.duration,
        'release_date': movie.release_date,
        'age_rating': movie.age_rating,
        'language': movie.language,
        'poster_url': movie.poster_url,
        'trailer_url': movie.trailer_url,
        'is_featured': movie.is_featured,
        'genres': [
            {'id': genre.id, 'name': genre.name}
            for genre in movie.genres.all()
        ],
    }


def _cinema_data(cinema):
    return {
        'id': cinema.id,
        'name': cinema.name,
        'street_address': cinema.street_address,
        'city': cinema.city,
        'postal_code': cinema.postal_code,
        'country': cinema.country,
    }


def _hall_data(hall):
    return {
        'id': hall.id,
        'cinema_id': hall.cinema_id,
        'cinema_name': hall.cinema.name,
        'name': hall.name,
        'screen_type': hall.screen_type,
        'capacity': hall.capacity,
    }


def _screening_data(screening):
    return {
        'id': screening.id,
        'movie_id': screening.movie_id,
        'movie_title': screening.movie.title,
        'hall_id': screening.hall_id,
        'hall_name': screening.hall.name,
        'screen_type': screening.hall.screen_type,
        'cinema_id': screening.hall.cinema_id,
        'cinema_name': screening.hall.cinema.name,
        'start_time': screening.start_time,
        'end_time': screening.end_time,
        'language': screening.language,
        'subtitles': screening.subtitles,
        'base_price': screening.base_price,
    }


@require_safe
def movies(request):
    results = (
        Movie.objects.filter(is_active=True)
        .prefetch_related('genres')
        .order_by('id')
    )
    return JsonResponse({'results': [_movie_data(movie) for movie in results]})


@require_safe
def movie_detail(request, movie_id):
    movie = get_object_or_404(
        Movie.objects.filter(is_active=True).prefetch_related('genres'),
        pk=movie_id,
    )
    return JsonResponse(_movie_data(movie))


@require_safe
def cinemas(request):
    results = Cinema.objects.order_by('id')
    return JsonResponse({'results': [_cinema_data(cinema) for cinema in results]})


@require_safe
def cinema_detail(request, cinema_id):
    cinema = get_object_or_404(Cinema, pk=cinema_id)
    return JsonResponse(_cinema_data(cinema))


@require_safe
def halls(request):
    results = CinemaHall.objects.select_related('cinema').order_by('id')
    return JsonResponse({'results': [_hall_data(hall) for hall in results]})


@require_safe
def hall_detail(request, hall_id):
    hall = get_object_or_404(
        CinemaHall.objects.select_related('cinema'),
        pk=hall_id,
    )
    return JsonResponse(_hall_data(hall))


@require_safe
def screenings(request):
    results = Screening.objects.select_related(
        'movie',
        'hall__cinema',
    ).order_by('start_time', 'id')
    return JsonResponse({
        'results': [_screening_data(screening) for screening in results],
    })


@require_safe
def screening_detail(request, screening_id):
    screening = get_object_or_404(
        Screening.objects.select_related('movie', 'hall__cinema'),
        pk=screening_id,
    )
    return JsonResponse(_screening_data(screening))


@require_safe
def screening_seats(request, screening_id):
    screening = get_object_or_404(Screening, pk=screening_id)
    booked_seat_ids = set(
        BookedSeat.objects.filter(screening=screening)
        .values_list('seat_id', flat=True)
    )
    seats = Seat.objects.filter(hall=screening.hall).order_by('row', 'number')

    return JsonResponse({
        'screening_id': screening.id,
        'base_price': screening.base_price,
        'seats': [
            {
                'id': seat.id,
                'row': seat.row,
                'number': seat.number,
                'available': seat.id not in booked_seat_ids,
            }
            for seat in seats
        ],
    })


@csrf_exempt
@require_POST
def create_booking(request):
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'error': 'Päringu sisu peab olema korrektne JSON.'}, status=400)

    if not isinstance(payload, dict):
        return JsonResponse({'error': 'Päringu sisu peab olema JSON-objekt.'}, status=400)

    customer = {}
    for field, max_length in (
        ('first_name', 1024),
        ('last_name', 1024),
        ('phone_number', 30),
        ('email', 1024),
    ):
        value = payload.get(field)
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > max_length:
            return JsonResponse({'error': f'Kontrolli välja „{field}“ väärtust.'}, status=400)
        customer[field] = value.strip()

    try:
        validate_email(customer['email'])
    except ValidationError:
        return JsonResponse({'error': 'Sisesta korrektne e-posti aadress.'}, status=400)

    screening_id = payload.get('screening_id')
    seat_ids = payload.get('seat_ids')
    if isinstance(screening_id, bool) or not isinstance(screening_id, int):
        return JsonResponse({'error': 'Vali kehtiv seanss.'}, status=400)
    if (
        not isinstance(seat_ids, list)
        or not seat_ids
        or any(isinstance(seat_id, bool) or not isinstance(seat_id, int) for seat_id in seat_ids)
        or len(set(seat_ids)) != len(seat_ids)
    ):
        return JsonResponse({'error': 'Vali vähemalt üks kehtiv istekoht.'}, status=400)

    try:
        with transaction.atomic():
            screening = get_object_or_404(
                Screening.objects.select_for_update(),
                pk=screening_id,
            )
            if screening.start_time <= timezone.now():
                return JsonResponse({'error': 'Selle seansi broneerimine pole enam võimalik.'}, status=400)

            seats = list(
                Seat.objects.filter(
                    hall=screening.hall,
                    id__in=seat_ids,
                ).order_by('id')
            )
            if len(seats) != len(seat_ids):
                return JsonResponse(
                    {'error': 'Valitud istekoht ei kuulu selle seansi saali.'},
                    status=400,
                )

            if BookedSeat.objects.filter(
                screening=screening,
                seat_id__in=seat_ids,
            ).exists():
                return JsonResponse(
                    {'error': 'Mõni valitud koht on vahepeal broneeritud. Vali teised kohad.'},
                    status=409,
                )

            user = User.objects.create(
                username=f'guest_{uuid4().hex}',
                first_name=customer['first_name'],
                last_name=customer['last_name'],
                phone_number=customer['phone_number'],
                email=customer['email'],
                password_hash=make_password(None),
            )
            total = screening.base_price * len(seats)
            booking = Booking.objects.create(
                user=user,
                screening=screening,
                total=total,
            )
            BookedSeat.objects.bulk_create([
                BookedSeat(
                    booking=booking,
                    screening=screening,
                    seat=seat,
                    price=screening.base_price,
                )
                for seat in seats
            ])
    except IntegrityError:
        return JsonResponse(
            {'error': 'Mõni valitud koht on vahepeal broneeritud. Värskenda istekohti.'},
            status=409,
        )

    return JsonResponse({
        'booking_id': booking.id,
        'status': booking.status,
        'total': booking.total,
        'seat_ids': seat_ids,
    }, status=201)
