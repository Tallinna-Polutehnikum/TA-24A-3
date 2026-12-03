# TA-24A-3 kinoprojekt

Kinoprojekti tehniline alus kasutab Vue 3 ja Vite'i kasutajaliidest, Django
backend'i ning PostgreSQL-i andmebaasi. Kõik kolm teenust on kirjeldatud failis
`docker-compose.yml`.

## Projekti hetkeseis

Praeguseks on olemas:

- Docker Compose'i arenduskeskkond PostgreSQL-i, Django ja Vue jaoks;
- Django `cinema` rakendus ning PostgreSQL-iga ühendatud mudelid;
- Django migratsioonid andmebaasi skeemi loomiseks ja muutmiseks;
- tervisekontrolli otspunkt `GET /api/cinema/`;
- filmide, kinode, saalide ja seansside lugemis-API;
- seansi vabade istekohtade päring ning külalisena broneeringu loomise API;
- `seed_demo` käsk seotud näidisandmete loomiseks;
- Vue kasutajaliides avalehe, filmide, kinode, žanrite, kasutaja, broneerimise
  ja kinokava vaadetega;
- avalehel tulevaste seanssidega filmide loend ning filmide vaates žanri ja
  seansi tüübi filtrid, broneerimisvaates istekoha valik.

Autentimine ja maksete töövoog pole veel rakendatud. Broneering luuakse
praegu külalisena ning seotakse sisestatud kontaktandmetega.

## Tehnoloogiad

- **Frontend:** Vue 3, Vite, Node.js 20
- **Backend:** Python 3.12, Django 5
- **Andmebaas:** PostgreSQL 16
- **Arenduskeskkond:** Docker Compose

## Koormustestimise tööriistad

| Nimi | Tööriist | Dokumentatsioon |
| --- | --- | --- |
| Jan Tahvonen | Locust | [Locust load testing](docs/testing/locust.md) |
| Siim | pgbench | [pgbench database load testing](docs/testing/pgbench.md) |

## Eeldused

- Docker Desktop koos Docker Compose'iga
- Git

## Käivitamine

Käivita käsud projekti juurkaustast:

```powershell
docker compose up --build -d
```

Backendi käivitamisel rakendatakse andmebaasi migratsioonid automaatselt.
Teenused on seejärel kättesaadavad:

- frontend: <http://localhost:5173>
- backend: <http://localhost:8000>
- tervisekontroll: <http://localhost:8000/api/cinema/>
- filmid: <http://localhost:8000/api/cinema/movies/>
- kinod: <http://localhost:8000/api/cinema/cinemas/>
- saalid: <http://localhost:8000/api/cinema/halls/>
- seansid: <http://localhost:8000/api/cinema/screenings/>

PostgreSQL pole hosti pordil avaldatud; backend ühendub sellega Compose'i võrgus
aadressil `db:5432`.

Frontend kasutab vaikimisi backend'i aadressi `http://localhost:8000`.
Teise aadressi kasutamiseks määra enne frontendi käivitamist
`VITE_API_URL`. Docker Compose'i seadistus määrab selle väärtuseks
`http://localhost:8000`.

Broneerimisvaates saab valida tulevase seansi, märkida vabad istekohad ja
luua külalisbroneeringu. Selleks küsib vorm ees- ja perekonnanime, e-posti
aadressi ning telefoni. Kasutajakonto, autentimine ja makse pole veel
rakendatud.

Tervisekontrolli õnnestunud vastus on:

```json
{"app": "cinema", "status": "ok"}
```

Kataloogi loendi vastus sisaldab `results` massiivi. Üksiku kirje saab kätte
ID järgi, näiteks `GET /api/cinema/movies/1/`. Need otspunktid toetavad ainult
GET- ja HEAD-päringuid; andmete muutmiseks mõeldud otspunktid pole veel
rakendatud.

## Indeksid

Seansside loend sorteeritakse ORM-päringus `start_time` ja seejärel `id` järgi.
Mudeli `Screening` liitindeks `(start_time, id)` toetab sama järjestust ning
tagab võrdsete algusaegade korral stabiilse järjestuse. Primaarvõtmete indeksid
loob Django automaatselt ID-põhiste detailpäringute jaoks ning välisvõtmete
indeksid seoste päringute ja JOIN-ide jaoks.

Unikaalsuspiirangud loovad samuti andmebaasiindeksid: istekohtade
`(hall, row, number)` indeks takistab saalis sama koha dubleerimist ja toetab
saali kohtade leidmist; filmi-žanri `(movie, genre)` indeks väldib sama seose
kordumist ning toetab filmi žanrite leidmist; broneeritud kohtade
`(screening, seat)` indeks tagab, et sama kohta ei broneerita samale seansile
kaks korda, ning toetab seansi kohtade kontrolli. Välisvõtmete üksikindeksid
toetavad ka nende seoste eraldi filtreerimist.

Filmide žanri- ja seansitüübi filtrid töötavad praegu frontend'is pärast kogu
kataloogi laadimist, mitte andmebaasipäringus; seetõttu ei lisata nendele
väljadele kasutamata indekseid. Kui filtreerimine viiakse backend'i, tuleb
indeksid valida tegelike ORM-päringute ning mõõdetud päringuplaanide alusel.

## Vahemälu plaan

Vahemälu pole praegu rakendatud. Kui kataloogi API-le lisatakse serveripoolne
vahemälu, salvestatakse serialiseeritud GET-vastused Django vahemälukihtis
järgmiste maksimaalsete kestustega:

| Andmed | Kestus | Põhjendus |
| --- | --- | --- |
| Filmide loend ja filmi detail | 5 minutit | Kataloogiandmed muutuvad harva |
| Kinode ja saalide loendid ning detailid | 5 minutit | Kataloogiandmed muutuvad harva |
| Seansside loend ja detail | 30 sekundit | Seansside ajakohasus ja algusaegade lähenemine |
| Tervisekontroll | Ei vahemälustata | Vastus peab peegeldama teenuse hetkeolekut |

Vahemäluklahvid peavad sisaldama otspunkti, detaili ID-d ja kõiki päringu
parameetreid, mis vastust mõjutavad. Kirje loomisel, muutmisel või kustutamisel
tühistatakse pärast andmebaasitehingu edukat commit'i vastava kataloogiosa
loendi- ja detailikirjed. Filmi muutmine tühistab ka seansside loendi vahemälu,
kui seansi vastuses näidatakse filmi andmeid; kino või saali muutmine tühistab
saalide ja seansside loendid. Seansi lisamine, muutmine või kustutamine
tühistab seansside loendi ning muudetud seansi detaili. Filmi-žanri seose
muutmine tühistab vastava filmi detaili ja filmide loendi. Tühistamine toimub
alles pärast commit'i, et vahemälu ei saaks salvestamata andmeid. Broneeringute,
maksete ega istekohtade saadavuse vastuseid ei panda vahemällu, kuni nende
muutuvad töövood on rakendatud. Kestus on varupiirang, mitte tühistamise
asendus.

Demoandmete loomiseks käivita:

```powershell
docker compose exec backend python manage.py seed_demo
```

Seeder loob fikseeritud algväärtusega seotud andmed: 40 kasutajat, 3 kino,
9 saali, 864 istekohta, 20 filmi, 10 žanri, 120 seanssi, 120 broneeringut,
120 makset ja 60 arvustust. Olemasolevaid kinoandmeid vaikimisi üle ei
kirjutata. Andmete teadlikuks kustutamiseks ja uuesti loomiseks kasuta:

```powershell
docker compose exec backend python manage.py seed_demo --clear
```

Peata teenused käsuga:

```powershell
docker compose down
```

Konteinerite peatamisel jäävad PostgreSQL-i andmed Docker volume'isse alles.
Nii konteinerite kui ka andmebaasiandmete kustutamiseks kasuta ainult siis,
kui see on soovitud:

```powershell
docker compose down -v
```

## Arendus

Kui muudad Django mudeleid, loo ja rakenda migratsioon:

```powershell
docker compose exec backend python manage.py makemigrations
docker compose exec backend python manage.py migrate
```

Backendi testide käivitamine:

```powershell
docker compose exec backend python manage.py test
```

Frontendist tootmisversiooni koostamine:

```powershell
docker compose exec frontend npm run build
```

Frontend'i saab väljaspool Dockerit käivitada ka otse `frontend` kaustast:

```powershell
npm install
npm run dev
```

Rakenduse peamised frontend'i marsruudid on `/`, `/KinoKava`, `/filmid`,
`/kinod`, `/kasutaja`, `/zanrid` ja `/broneerimine`. Arenduse ajal laetakse
filmide ja seansside andmed backendi API-st.

Täiendav tehniline kirjeldus, andmemudel ja arendusplaan on failis
[`documentation.md`](documentation.md).
Projekti peamised funktsionaalsed ja mittefunktsionaalsed nõuded ning esialgne
arhitektuurijoonis on failis [`SRS.md`](SRS.md).

## Git workflow 

Kasutame töövoogu, kus `main` sisaldab alati viimast stabiilset versiooni.
Mõlemad arendajad teevad oma ülesanded eraldi branch'is ning muudatused
jõuavad `main`-i Pull Request'i kaudu.

### Branchide põhimõte

Ära tee otse `main`-i commit'e. Iga ülesanne või parandus saab oma branch'i:

```text
main
├── feature/user-login
├── feature/movie-page
├── fix/mobile-layout
└── docs/update-readme
```

Branchi nimekujud:

- `feature/<ülesanne>` – uus funktsionaalsus;
- `fix/<probleem>` – vea parandus;
- `refactor/<teema>` – koodi ümberkorraldamine ilma käitumist muutmata;
- `docs/<teema>` – dokumentatsiooni muudatus.

### Uue ülesande alustamine

Alusta alati värske `main`-i pealt:

```powershell
git switch main
git pull origin main
git switch -c feature/my-task
```

Üks branch peaks käsitlema ühte selgelt piiritletud ülesannet. Kui kaks
arendajat töötavad sama suure funktsionaalsuse kallal, jaga see võimalusel
eraldi ülesanneteks ja branch'ideks, näiteks `feature/login-ui` ja
`feature/login-api`. See vähendab merge-konflikte.

### Commitimise reeglid

Commit olgu väike ja sisaldagu ühte loogilist muudatust. Väldi commit'e nagu
`update`, `changes` või `finished everything`.

Soovitatav vorm on:

```text
<tüüp>: <lühike kirjeldus>
```

Näited:

```text
feat: add login form
fix: show booking validation error
refactor: simplify movie query
test: add booking tests
docs: update development workflow
```

Töö käigus:

```powershell
git status
git add <muudetud-failid>
git commit -m "feat: add movie filtering"
git push -u origin feature/my-task
```

Ära lisa ühte commit'i sõltumatuid muudatusi. Enne commitimist kontrolli,
et lisad ainult selle ülesandega seotud failid.

### `main`-i muudatuste sünkroonimine

Kui teine arendaja on oma Pull Request'i `main`-i merge'inud, uuenda enda
branch'i enne töö jätkamist:

```powershell
git switch main
git pull origin main
git switch feature/my-task
git rebase main
git push --force-with-lease origin feature/my-task
```

`rebase` sobib branch'i puhul, mida kasutad ainult sina. Kui branch'i kasutab
mitu inimest, kasuta selle asemel merge'i:

```powershell
git switch feature/my-task
git merge main
git push origin feature/my-task
```

Konflikti korral lahenda konflikt, testi projekt üle ning lõpeta rebase või
merge vastava Git'i juhise järgi. Ära kasuta tavalist `--force` käsku, sest
see võib teise arendaja commit'id kustutada.

### Pull Request'i protsess

Kui ülesanne on valmis:

```powershell
git push -u origin feature/my-task
```

Ava GitHubis Pull Request kujul:

```text
feature/my-task -> main
```

Pull Request'is kirjelda:

- mida muudeti;
- kuidas muudatust testida;
- millised piirangud või lahtised küsimused on teada;
- vajadusel lisa ekraanipildid.

Teine arendaja vaatab koodi üle, testib muudatust ja kontrollib, et
olemasolev funktsionaalsus ei ole katki. Pärast review'd ja edukat testimist
merge'itakse Pull Request `main`-i. `main`-i otse pushimine peaks olema
keelatud.

Enne Pull Request'i kontrolli vähemalt:

```powershell
docker compose exec backend python manage.py test
docker compose exec frontend npm run build
```

### Tööpäeva lõpp ja branch'i koristamine

Pärast Pull Request'i merge'imist uuenda kohalikku `main`-i ja kustuta
mittevajalik kohalik branch:

```powershell
git switch main
git pull origin main
git branch -d feature/my-task
```

Nii jäävad branchid lühiajaliseks, `main` püsib ülevaatlik ja mõlemad
arendajad alustavad järgmisi ülesandeid samast lähtekohast.
