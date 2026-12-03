<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const screenings = ref([])
const movieTitle = ref('')
const seats = ref([])
const selectedScreeningId = ref('')
const selectedSeatIds = ref(new Set())
const loading = ref(true)
const loadingSeats = ref(false)
const submitting = ref(false)
const pageError = ref('')
const seatsError = ref('')
const bookingError = ref('')
const bookingSuccess = ref('')
const customer = ref({
  firstName: '',
  lastName: '',
  email: '',
  phoneNumber: '',
})

const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000'
let seatRequestId = 0

const movieId = computed(() => {
  const id = Number(route.query.movie)
  return Number.isInteger(id) && id > 0 ? id : null
})

const availableScreenings = computed(() => screenings.value.filter(screening => {
  const isUpcoming = new Date(screening.start_time).getTime() > Date.now()
  return isUpcoming && (!movieId.value || Number(screening.movie_id) === movieId.value)
}))

const selectedScreening = computed(() =>
  availableScreenings.value.find(
    screening => String(screening.id) === selectedScreeningId.value,
  ),
)

const seatRows = computed(() => {
  const rows = new Map()
  for (const seat of seats.value) {
    if (!rows.has(seat.row)) rows.set(seat.row, [])
    rows.get(seat.row).push(seat)
  }

  return Array.from(rows, ([name, rowSeats]) => ({
    name,
    seats: rowSeats.sort((first, second) => first.number - second.number),
  })).sort((first, second) => first.name.localeCompare(second.name, 'et'))
})

const maxSeatNumber = computed(() =>
  Math.max(1, ...seats.value.map(seat => seat.number)),
)

const selectedSeats = computed(() =>
  seats.value
    .filter(seat => selectedSeatIds.value.has(seat.id))
    .sort((first, second) =>
      first.row.localeCompare(second.row, 'et') || first.number - second.number,
    ),
)

const bookingTotal = computed(() =>
  (Number(selectedScreening.value?.base_price) || 0) * selectedSeats.value.length,
)

function formatScreening(screening) {
  const date = new Intl.DateTimeFormat('et-EE', {
    weekday: 'short',
    day: 'numeric',
    month: 'long',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(screening.start_time))

  return `${date} · ${screening.cinema_name} · ${screening.hall_name}`
}

function formatPrice(price) {
  return new Intl.NumberFormat('et-EE', {
    style: 'currency',
    currency: 'EUR',
  }).format(Number(price))
}

function toggleSeat(seat) {
  if (!seat.available) return

  const nextSelection = new Set(selectedSeatIds.value)
  if (nextSelection.has(seat.id)) {
    nextSelection.delete(seat.id)
  } else {
    nextSelection.add(seat.id)
  }

  selectedSeatIds.value = nextSelection
  bookingError.value = ''
  bookingSuccess.value = ''
}

async function loadSeats(screeningId) {
  const requestId = ++seatRequestId
  seats.value = []
  selectedSeatIds.value = new Set()
  seatsError.value = ''
  bookingError.value = ''
  bookingSuccess.value = ''

  if (!screeningId) return

  loadingSeats.value = true
  try {
    const response = await fetch(`${apiUrl}/api/cinema/screenings/${screeningId}/seats/`)
    if (!response.ok) throw new Error('Seansi istekohtade laadimine ebaõnnestus.')

    const data = await response.json()
    if (requestId === seatRequestId) seats.value = data.seats
  } catch (error) {
    if (requestId === seatRequestId) seatsError.value = error.message
  } finally {
    if (requestId === seatRequestId) loadingSeats.value = false
  }
}

async function loadPage() {
  loading.value = true
  pageError.value = ''
  screenings.value = []
  movieTitle.value = ''
  selectedScreeningId.value = ''

  try {
    const screeningRequest = fetch(`${apiUrl}/api/cinema/screenings/`)
    const movieRequest = movieId.value
      ? fetch(`${apiUrl}/api/cinema/movies/${movieId.value}/`)
      : Promise.resolve(null)
    const [screeningsResponse, movieResponse] = await Promise.all([
      screeningRequest,
      movieRequest,
    ])

    if (!screeningsResponse.ok) throw new Error('Seansside laadimine ebaõnnestus.')
    if (movieResponse && !movieResponse.ok) throw new Error('Filmi laadimine ebaõnnestus.')

    const screeningsData = await screeningsResponse.json()
    screenings.value = screeningsData.results

    if (movieResponse) {
      const movie = await movieResponse.json()
      movieTitle.value = movie.title
    }

    const requestedScreening = String(route.query.screening || '')
    if (availableScreenings.value.some(screening => String(screening.id) === requestedScreening)) {
      selectedScreeningId.value = requestedScreening
    }
  } catch (error) {
    pageError.value = error.message
  } finally {
    loading.value = false
  }
}

async function submitBooking() {
  if (!selectedScreening.value || selectedSeats.value.length === 0) return

  submitting.value = true
  bookingError.value = ''
  bookingSuccess.value = ''

  try {
    const response = await fetch(`${apiUrl}/api/cinema/bookings/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        screening_id: selectedScreening.value.id,
        seat_ids: selectedSeats.value.map(seat => seat.id),
        first_name: customer.value.firstName,
        last_name: customer.value.lastName,
        email: customer.value.email,
        phone_number: customer.value.phoneNumber,
      }),
    })
    const result = await response.json()

    if (!response.ok) {
      throw new Error(result.error || 'Broneeringu tegemine ebaõnnestus.')
    }

    const successMessage = `Broneering #${result.booking_id} on loodud. Kogusumma: ${formatPrice(result.total)}.`
    await loadSeats(selectedScreeningId.value)
    bookingSuccess.value = successMessage
  } catch (error) {
    if (error.message.includes('broneeritud')) {
      await loadSeats(selectedScreeningId.value)
    }
    bookingError.value = error.message
  } finally {
    submitting.value = false
  }
}

watch(() => route.query.movie, loadPage, { immediate: true })
watch(selectedScreeningId, loadSeats)
</script>

<template>
  <section class="booking-page">
    <header class="booking-heading">
      <span class="booking-eyebrow">Kinokava · broneerimine</span>
      <h1>Vali istekohad</h1>
      <p>
        <template v-if="movieTitle">{{ movieTitle }} · vali seanss ja endale sobivad kohad.</template>
        <template v-else>Vali seanss, märgi vabad kohad ning kinnita broneering.</template>
      </p>
    </header>

    <div class="booking-content">
      <section class="seat-selection" aria-label="Seansi ja istekohtade valimine">
        <label class="screening-picker">
          <span>Seanss</span>
          <select v-model="selectedScreeningId" :disabled="loading || availableScreenings.length === 0">
            <option value="">Vali seanss</option>
            <option
              v-for="screening in availableScreenings"
              :key="screening.id"
              :value="String(screening.id)"
            >
              {{ formatScreening(screening) }}
            </option>
          </select>
        </label>

        <p v-if="loading" class="booking-notice" role="status">Laen seansse...</p>
        <p v-else-if="pageError" class="booking-notice booking-error" role="alert">
          {{ pageError }}
        </p>
        <p v-else-if="availableScreenings.length === 0" class="booking-notice">
          <template v-if="movieId">Sellele filmile ei ole tulevasi seansse saadaval.</template>
          <template v-else>Tulevasi seansse pole saadaval.</template>
        </p>

        <template v-if="selectedScreening">
          <div class="screening-summary">
            <div>
              <strong>{{ selectedScreening.movie_title }}</strong>
              <span>{{ selectedScreening.cinema_name }} · {{ selectedScreening.hall_name }}</span>
            </div>
            <span class="ticket-price">{{ formatPrice(selectedScreening.base_price) }} / koht</span>
          </div>

          <p v-if="loadingSeats" class="booking-notice" role="status">Laen istekohti...</p>
          <p v-else-if="seatsError" class="booking-notice booking-error" role="alert">
            {{ seatsError }}
          </p>
          <div v-else-if="seats.length" class="seat-map">
            <div class="screen-label">EKRAAN</div>

            <div class="seat-legend" aria-label="Istekohtade tähistus">
              <span><i class="seat-swatch"></i> Vaba</span>
              <span><i class="seat-swatch is-selected"></i> Valitud</span>
              <span><i class="seat-swatch is-booked"></i> Broneeritud</span>
            </div>

            <div class="seat-rows" aria-label="Istekohtade kaart">
              <div v-for="row in seatRows" :key="row.name" class="seat-row">
                <span class="row-label">{{ row.name }}</span>
                <div
                  class="seat-row__seats"
                  :style="{ '--seat-columns': maxSeatNumber }"
                >
                  <button
                    v-for="seat in row.seats"
                    :key="seat.id"
                    type="button"
                    class="seat"
                    :class="{
                      'is-selected': selectedSeatIds.has(seat.id),
                      'is-booked': !seat.available,
                    }"
                    :style="{ gridColumn: seat.number }"
                    :disabled="!seat.available || loadingSeats"
                    :aria-pressed="selectedSeatIds.has(seat.id)"
                    :aria-label="`${row.name} rida, koht ${seat.number}${seat.available ? '' : ', broneeritud'}`"
                    @click="toggleSeat(seat)"
                  >
                    {{ seat.number }}
                  </button>
                </div>
                <span class="row-label">{{ row.name }}</span>
              </div>
            </div>
            <p v-if="!selectedSeats.length" class="seat-hint">
              Koha valimiseks vajuta vabale istekohale.
            </p>
          </div>
          <p v-else class="booking-notice">
            Selle saali istekohtade andmed pole saadaval.
          </p>
        </template>
        <p v-else-if="!loading && !pageError && availableScreenings.length" class="booking-notice">
          Istekohtade nägemiseks vali esmalt seanss.
        </p>
      </section>

      <aside class="booking-checkout" aria-label="Broneeringu andmed">
        <h2>Broneering</h2>
        <p v-if="bookingSuccess" class="form-message booking-success" role="status">
          {{ bookingSuccess }}
        </p>
        <p v-if="!selectedSeats.length" class="checkout-hint">
          Vali kaardilt kohad, mida soovid broneerida.
        </p>
        <template v-else>
          <div class="selected-summary">
            <span>{{ selectedSeats.length }} {{ selectedSeats.length === 1 ? 'koht' : 'kohta' }}</span>
            <strong>{{ formatPrice(bookingTotal) }}</strong>
          </div>
          <p class="selected-seat-list">
            {{ selectedSeats.map(seat => `${seat.row}${seat.number}`).join(', ') }}
          </p>

          <form class="customer-form" @submit.prevent="submitBooking">
            <label>
              Eesnimi
              <input v-model.trim="customer.firstName" autocomplete="given-name" required maxlength="1024">
            </label>
            <label>
              Perekonnanimi
              <input v-model.trim="customer.lastName" autocomplete="family-name" required maxlength="1024">
            </label>
            <label>
              E-post
              <input
                v-model.trim="customer.email"
                type="email"
                autocomplete="email"
                required
                maxlength="1024"
              >
            </label>
            <label>
              Telefon
              <input
                v-model.trim="customer.phoneNumber"
                type="tel"
                autocomplete="tel"
                required
                maxlength="30"
              >
            </label>
            <p v-if="bookingError" class="form-message booking-error" role="alert">
              {{ bookingError }}
            </p>
            <button class="confirm-button" type="submit" :disabled="submitting || !selectedScreening">
              {{ submitting ? 'Broneerin...' : 'Kinnita broneering' }}
            </button>
          </form>
        </template>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.booking-page {
  --booking-bg: #100d0e;
  --booking-panel: #1b1517;
  --booking-paper: #f5eeee;
  --booking-muted: #b7a9a9;
  --booking-highlight: #d97788;
  min-height: calc(100vh - 72px);
  padding: clamp(2rem, 5vw, 4rem) max(1rem, calc((100% - 1180px) / 2));
  color: var(--booking-paper);
  background:
    radial-gradient(ellipse at 82% 0%, rgba(142, 38, 57, 0.2), transparent 34rem),
    var(--booking-bg);
}

.booking-heading {
  margin-bottom: 2rem;
  text-align: left;
}

.booking-eyebrow {
  display: block;
  margin-bottom: 0.6rem;
  color: var(--booking-highlight);
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}

.booking-heading h1 {
  padding: 0;
  color: var(--booking-paper);
  font-size: clamp(2.2rem, 5vw, 3.5rem);
}

.booking-heading p {
  max-width: none;
  margin: 0.7rem 0 0;
  color: var(--booking-muted);
  font-size: 1rem;
  text-align: left;
}

.booking-content {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(17rem, 21rem);
  align-items: start;
  gap: 1.25rem;
}

.seat-selection,
.booking-checkout {
  min-width: 0;
  padding: clamp(1rem, 2.5vw, 1.5rem);
  border: 1px solid rgba(245, 238, 238, 0.1);
  border-radius: 0.85rem;
  background: rgba(27, 21, 23, 0.94);
  box-shadow: 0 18px 40px rgba(0, 0, 0, 0.24);
}

.screening-picker {
  display: grid;
  gap: 0.45rem;
  color: var(--booking-muted);
  font-size: 0.8rem;
  font-weight: 600;
}

.screening-picker select,
.customer-form input {
  width: 100%;
  min-height: 2.8rem;
  padding: 0.65rem 0.75rem;
  border: 1px solid rgba(245, 238, 238, 0.15);
  border-radius: 0.45rem;
  color: var(--booking-paper);
  background: rgba(10, 9, 8, 0.55);
  font: inherit;
}

.screening-picker select:focus,
.customer-form input:focus {
  border-color: var(--booking-highlight);
  outline: 2px solid rgba(217, 119, 136, 0.28);
}

.screening-picker select:disabled {
  opacity: 0.7;
}

.screening-picker option {
  color: var(--booking-bg);
  background: var(--booking-paper);
}

.booking-notice {
  margin: 1.25rem 0 0;
  color: var(--booking-muted);
  font-size: 0.9rem;
  text-align: left;
}

.booking-error {
  color: #f1a4b0;
}

.screening-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  margin-top: 1.25rem;
  padding: 0.85rem 1rem;
  border: 1px solid rgba(245, 238, 238, 0.1);
  border-radius: 0.55rem;
  background: rgba(245, 238, 238, 0.04);
}

.screening-summary div {
  display: grid;
  gap: 0.2rem;
}

.screening-summary strong {
  color: var(--booking-paper);
}

.screening-summary span,
.ticket-price {
  color: var(--booking-muted);
  font-size: 0.82rem;
}

.ticket-price {
  flex: 0 0 auto;
  color: var(--booking-highlight) !important;
  font-weight: 700;
}

.seat-map {
  margin-top: 1.5rem;
}

.screen-label {
  width: min(80%, 35rem);
  margin: 0 auto 1.5rem;
  padding: 0.45rem;
  border-radius: 0 0 50% 50%;
  color: var(--booking-bg);
  background: linear-gradient(180deg, #f5eeee, #b7a9a9);
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.2em;
  text-align: center;
  box-shadow: 0 8px 22px rgba(245, 238, 238, 0.12);
}

.seat-legend {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 0.6rem 1.2rem;
  margin-bottom: 1.25rem;
  color: var(--booking-muted);
  font-size: 0.75rem;
}

.seat-legend span {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
}

.seat-swatch {
  width: 0.85rem;
  height: 0.75rem;
  border: 1px solid rgba(245, 238, 238, 0.35);
  border-radius: 0.25rem 0.25rem 0.15rem 0.15rem;
  background: rgba(245, 238, 238, 0.14);
}

.seat-swatch.is-selected {
  border-color: var(--booking-highlight);
  background: var(--booking-highlight);
}

.seat-swatch.is-booked {
  border-color: #675b5e;
  background: #675b5e;
}

.seat-rows {
  display: grid;
  gap: 0.45rem;
  overflow-x: auto;
  padding: 0.3rem 0 0.8rem;
}

.seat-row {
  display: grid;
  grid-template-columns: 1.25rem minmax(0, 1fr) 1.25rem;
  align-items: center;
  gap: 0.4rem;
  min-width: max-content;
}

.row-label {
  color: var(--booking-muted);
  font-size: 0.7rem;
  text-align: center;
}

.seat-row__seats {
  display: grid;
  grid-template-columns: repeat(var(--seat-columns), minmax(1.65rem, 2rem));
  justify-content: center;
  gap: 0.35rem;
}

.seat {
  min-width: 0;
  height: 1.8rem;
  padding: 0;
  border: 1px solid rgba(245, 238, 238, 0.34);
  border-radius: 0.35rem 0.35rem 0.2rem 0.2rem;
  color: var(--booking-paper);
  background: rgba(245, 238, 238, 0.12);
  cursor: pointer;
  font-size: 0.67rem;
  transition: background-color 140ms ease, border-color 140ms ease, transform 140ms ease;
}

.seat:hover:not(:disabled) {
  border-color: var(--booking-highlight);
  transform: translateY(-2px);
}

.seat.is-selected {
  border-color: var(--booking-highlight);
  color: var(--booking-bg);
  background: var(--booking-highlight);
}

.seat.is-booked {
  border-color: #675b5e;
  color: #c1b6b8;
  background: #675b5e;
  cursor: not-allowed;
  opacity: 0.7;
}

.seat:focus-visible {
  outline: 2px solid var(--booking-paper);
  outline-offset: 2px;
}

.seat-hint,
.checkout-hint {
  margin: 0.8rem 0 0;
  color: var(--booking-muted);
  font-size: 0.82rem;
}

.booking-checkout h2 {
  color: var(--booking-paper);
  font-size: 1.4rem;
}

.selected-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.8rem;
  margin-top: 1rem;
  padding-bottom: 0.8rem;
  border-bottom: 1px solid rgba(245, 238, 238, 0.12);
  color: var(--booking-muted);
  font-size: 0.9rem;
}

.selected-summary strong {
  color: var(--booking-highlight);
  font-size: 1.1rem;
}

.selected-seat-list {
  margin-top: 0.6rem;
  color: var(--booking-paper);
  font-size: 0.85rem;
}

.customer-form {
  display: grid;
  gap: 0.8rem;
  margin-top: 1.2rem;
}

.customer-form label {
  display: grid;
  gap: 0.35rem;
  color: var(--booking-muted);
  font-size: 0.78rem;
}

.customer-form input {
  min-height: 2.6rem;
  font-size: 0.9rem;
}

.form-message {
  margin: 0;
  font-size: 0.82rem;
}

.booking-success {
  color: #a7d8b5;
}

.confirm-button {
  min-height: 2.9rem;
  margin-top: 0.25rem;
  padding: 0.7rem 1rem;
  border: 1px solid var(--booking-highlight);
  border-radius: 999px;
  color: var(--booking-bg);
  background: var(--booking-highlight);
  cursor: pointer;
  font: inherit;
  font-size: 0.88rem;
  font-weight: 700;
}

.confirm-button:hover:not(:disabled),
.confirm-button:focus-visible {
  border-color: #e7a0ad;
  background: #e7a0ad;
}

.confirm-button:disabled {
  cursor: wait;
  opacity: 0.7;
}

@media (max-width: 850px) {
  .booking-content {
    grid-template-columns: minmax(0, 1fr);
  }

  .booking-checkout {
    order: 2;
  }
}

@media (max-width: 480px) {
  .booking-page {
    padding: 1.5rem 0.75rem;
  }

  .seat-selection,
  .booking-checkout {
    padding: 1rem 0.75rem;
  }

  .screening-summary {
    align-items: flex-start;
    flex-direction: column;
    gap: 0.35rem;
  }

  .seat-row__seats {
    grid-template-columns: repeat(var(--seat-columns), minmax(1.5rem, 1.75rem));
    gap: 0.25rem;
  }

  .seat {
    height: 1.65rem;
    font-size: 0.62rem;
  }
}
</style>
