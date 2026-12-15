import requests
from tavily import TavilyClient

from app.core.config import settings


# =========================================================
# TAVILY WEB SEARCH
# =========================================================

tavily_client = TavilyClient(
    api_key=settings.TAVILY_API_KEY
)


def web_search(query: str) -> dict:
    """Search the web using Tavily."""

    query = query.strip()

    if not query:
        return {
            "success": False,
            "error": "Search query cannot be empty.",
        }

    try:
        response = tavily_client.search(
            query=query,
            search_depth="basic",
            max_results=5,
        )

        return {
            "success": True,
            "query": query,
            "results": response.get("results", []),
        }

    except Exception:
        return {
            "success": False,
            "error": "Web search failed. Please try again.",
        }


# =========================================================
# TMDB MOVIE SEARCH
# =========================================================

def movie_search(query: str) -> dict:
    """Search movies using The Movie Database API."""

    query = query.strip()

    if not query:
        return {
            "success": False,
            "error": "Movie search query cannot be empty.",
        }

    try:
        response = requests.get(
            "https://api.themoviedb.org/3/search/movie",
            headers={
                "Authorization": f"Bearer {settings.TMDB_API_TOKEN}",
                "accept": "application/json",
            },
            params={
                "query": query,
                "include_adult": False,
                "language": "en-US",
                "page": 1,
            },
            timeout=15,
        )

        response.raise_for_status()
        data = response.json()

        movies = []

        for item in data.get("results", [])[:5]:
            movies.append({
                "id": item.get("id"),
                "title": item.get("title"),
                "overview": item.get("overview"),
                "release_date": item.get("release_date"),
                "rating": item.get("vote_average"),
                "poster_path": item.get("poster_path"),
            })

        return {
            "success": True,
            "query": query,
            "results": movies,
        }

    except requests.HTTPError as exc:
        response = exc.response
        return {
            "success": False,
            "error": f"TMDB HTTP {response.status_code}: {response.text[:300]}",
        }

    except requests.RequestException as exc:
        return {
            "success": False,
            "error": f"TMDB connection error: {type(exc).__name__}",
        }


# =========================================================
# TMDB NOW PLAYING MOVIES
# =========================================================

def now_playing_movies(page: int = 1) -> dict:
    """Get movies currently listed in Indian theatres by TMDB."""

    try:
        response = requests.get(
            "https://api.themoviedb.org/3/movie/now_playing",
            headers={
                "Authorization": f"Bearer {settings.TMDB_API_TOKEN}",
                "accept": "application/json",
            },
            params={
                "language": "en-IN",
                "region": "IN",
                "page": page,
            },
            timeout=15,
        )

        response.raise_for_status()
        data = response.json()

        movies = []

        for item in data.get("results", []):
            movies.append({
                "id": item.get("id"),
                "title": item.get("title"),
                "overview": item.get("overview"),
                "release_date": item.get("release_date"),
                "rating": item.get("vote_average"),
                "poster_path": item.get("poster_path"),
                "backdrop_path": item.get("backdrop_path"),
            })

        return {
            "success": True,
            "page": data.get("page", page),
            "total_pages": data.get("total_pages", 0),
            "total_results": data.get("total_results", 0),
            "results": movies,
        }

    except requests.HTTPError as exc:
        response = exc.response
        return {
            "success": False,
            "error": f"TMDB HTTP {response.status_code}: {response.text[:300]}",
        }

    except requests.RequestException as exc:
        return {
            "success": False,
            "error": f"TMDB connection error: {type(exc).__name__}",
        }


# =========================================================
# TMDB POPULAR AND UPCOMING MOVIES
# =========================================================

def discover_movies(category: str = "popular", page: int = 1) -> dict:
    """Discover popular or upcoming movies from TMDB."""

    allowed_categories = {
        "popular": "popular",
        "upcoming": "upcoming",
    }

    if category not in allowed_categories:
        return {
            "success": False,
            "error": "Invalid movie category.",
        }

    try:
        response = requests.get(
            f"https://api.themoviedb.org/3/movie/{allowed_categories[category]}",
            headers={
                "Authorization": f"Bearer {settings.TMDB_API_TOKEN}",
                "accept": "application/json",
            },
            params={
                "language": "en-IN",
                "region": "IN",
                "page": page,
            },
            timeout=15,
        )

        response.raise_for_status()
        data = response.json()

        movies = [
            {
                "id": item.get("id"),
                "title": item.get("title"),
                "overview": item.get("overview"),
                "release_date": item.get("release_date"),
                "rating": item.get("vote_average"),
                "poster_path": item.get("poster_path"),
            }
            for item in data.get("results", [])
        ]

        return {
            "success": True,
            "category": category,
            "total_results": data.get("total_results", 0),
            "results": movies,
        }

    except requests.HTTPError as exc:
        return {
            "success": False,
            "error": f"TMDB HTTP {exc.response.status_code}",
        }

    except requests.RequestException as exc:
        return {
            "success": False,
            "error": f"TMDB connection error: {type(exc).__name__}",
        }


# =========================================================
# TMDB MALAYALAM MOVIES (ORIGINAL LANGUAGE = ML)
# =========================================================

def malayalam_movies(category: str = "latest", page: int = 1) -> dict:
    """Discover latest, popular, or top-rated Malayalam movies from TMDB."""

    sort_map = {
        "latest": "primary_release_date.desc",
        "popular": "popularity.desc",
        "top_rated": "vote_average.desc",
    }
    sort_by = sort_map.get(category, "primary_release_date.desc")

    params = {
        "language": "en-IN",
        "region": "IN",
        "with_original_language": "ml",
        "sort_by": sort_by,
        "release_date.lte": "2026-12-31",
        "page": page,
    }
    if category == "top_rated":
        params["vote_count.gte"] = 10

    try:
        response = requests.get(
            "https://api.themoviedb.org/3/discover/movie",
            headers={
                "Authorization": f"Bearer {settings.TMDB_API_TOKEN}",
                "accept": "application/json",
            },
            params=params,
            timeout=15,
        )

        response.raise_for_status()
        data = response.json()

        movies = [
            {
                "id": item.get("id"),
                "title": item.get("title"),
                "original_title": item.get("original_title"),
                "overview": item.get("overview"),
                "release_date": item.get("release_date"),
                "rating": item.get("vote_average"),
                "poster_path": item.get("poster_path"),
            }
            for item in data.get("results", [])[:10]
        ]

        return {
            "success": True,
            "language_filter": "ml",
            "category": category,
            "total_results": data.get("total_results", 0),
            "results": movies,
        }

    except requests.HTTPError as exc:
        return {
            "success": False,
            "error": f"TMDB HTTP {exc.response.status_code}",
        }

    except requests.RequestException as exc:
        return {
            "success": False,
            "error": f"TMDB connection error: {type(exc).__name__}",
        }


# =========================================================
# TMDB LANGUAGE / YEAR FILTERED DISCOVER MOVIES
# =========================================================

def discover_movies_filtered(
    language_code: str | None = None,
    category: str = "latest",
    page: int = 1,
) -> dict:
    """Discover latest, popular, or top-rated movies optionally filtered by language."""

    sort_map = {
        "latest": "primary_release_date.desc",
        "popular": "popularity.desc",
        "top_rated": "vote_average.desc",
    }
    sort_by = sort_map.get(category, "primary_release_date.desc")

    params = {
        "language": "en-IN",
        "region": "IN",
        "sort_by": sort_by,
        "release_date.lte": "2026-12-31",
        "vote_count.gte": 10 if category == "top_rated" else (1 if language_code != "ml" else 0),
        "page": page,
    }
    if language_code:
        params["with_original_language"] = language_code

    try:
        response = requests.get(
            "https://api.themoviedb.org/3/discover/movie",
            headers={
                "Authorization": f"Bearer {settings.TMDB_API_TOKEN}",
                "accept": "application/json",
            },
            params=params,
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()

        movies = [
            {
                "id": item.get("id"),
                "title": item.get("title"),
                "original_title": item.get("original_title"),
                "original_language": item.get("original_language"),
                "overview": item.get("overview"),
                "release_date": item.get("release_date"),
                "rating": item.get("vote_average"),
                "poster_path": item.get("poster_path"),
            }
            for item in data.get("results", [])[:10]
        ]

        return {
            "success": True,
            "language_filter": language_code or "all",
            "category": category,
            "total_results": data.get("total_results", 0),
            "results": movies,
        }

    except Exception as exc:
        return {
            "success": False,
            "error": f"TMDB discover error: {str(exc)}",
        }


# =========================================================
# TMDB MOVIE DETAILS
# =========================================================

def movie_details(movie_id: int) -> dict:
    """Get detailed information about a movie from TMDB."""

    try:
        response = requests.get(
            f"https://api.themoviedb.org/3/movie/{movie_id}",
            headers={
                "Authorization": f"Bearer {settings.TMDB_API_TOKEN}",
                "accept": "application/json",
            },
            params={
                "language": "en-IN",
            },
            timeout=15,
        )

        response.raise_for_status()
        item = response.json()

        return {
            "success": True,
            "id": item.get("id"),
            "title": item.get("title"),
            "overview": item.get("overview"),
            "release_date": item.get("release_date"),
            "runtime": item.get("runtime"),
            "rating": item.get("vote_average"),
            "genres": [
                genre.get("name")
                for genre in item.get("genres", [])
            ],
            "poster_path": item.get("poster_path"),
            "backdrop_path": item.get("backdrop_path"),
            "status": item.get("status"),
            "budget": item.get("budget"),
            "revenue": item.get("revenue"),
        }

    except requests.HTTPError as exc:
        return {
            "success": False,
            "error": f"TMDB HTTP {exc.response.status_code}",
        }

    except requests.RequestException as exc:
        return {
            "success": False,
            "error": f"TMDB connection error: {type(exc).__name__}",
        }


# =========================================================
# TMDB MOVIE CAST AND CREW
# =========================================================

def movie_credits(movie_id: int) -> dict:
    """Get movie cast and crew from TMDB."""

    try:
        response = requests.get(
            f"https://api.themoviedb.org/3/movie/{movie_id}/credits",
            headers={
                "Authorization": f"Bearer {settings.TMDB_API_TOKEN}",
                "accept": "application/json",
            },
            timeout=15,
        )

        response.raise_for_status()
        data = response.json()

        cast = [
            {
                "name": person.get("name"),
                "character": person.get("character"),
                "profile_path": person.get("profile_path"),
            }
            for person in data.get("cast", [])[:10]
        ]

        crew = [
            {
                "name": person.get("name"),
                "job": person.get("job"),
                "department": person.get("department"),
            }
            for person in data.get("crew", [])
            if person.get("job") in ["Director", "Writer", "Screenplay"]
        ]

        return {
            "success": True,
            "movie_id": movie_id,
            "cast": cast,
            "crew": crew,
        }

    except requests.HTTPError as exc:
        return {
            "success": False,
            "error": f"TMDB HTTP {exc.response.status_code}",
        }

    except requests.RequestException as exc:
        return {
            "success": False,
            "error": f"TMDB connection error: {type(exc).__name__}",
        }


# =========================================================
# TMDB MOVIE TRAILERS AND VIDEOS
# =========================================================

def movie_videos(movie_id: int) -> dict:
    """Get movie trailers and videos from TMDB."""

    try:
        response = requests.get(
            f"https://api.themoviedb.org/3/movie/{movie_id}/videos",
            headers={
                "Authorization": f"Bearer {settings.TMDB_API_TOKEN}",
                "accept": "application/json",
            },
            params={"language": "en-US"},
            timeout=15,
        )

        response.raise_for_status()
        data = response.json()

        videos = [
            {
                "name": video.get("name"),
                "key": video.get("key"),
                "site": video.get("site"),
                "type": video.get("type"),
                "official": video.get("official"),
            }
            for video in data.get("results", [])
            if video.get("site") == "YouTube"
        ]

        return {
            "success": True,
            "movie_id": movie_id,
            "videos": videos,
        }

    except requests.HTTPError as exc:
        return {
            "success": False,
            "error": f"TMDB HTTP {exc.response.status_code}",
        }

    except requests.RequestException as exc:
        return {
            "success": False,
            "error": f"TMDB connection error: {type(exc).__name__}",
        }


# =========================================================
# BOOKMYSHOW MOVIE REDIRECT
# =========================================================

def bookmyshow_movie_redirect(movie_title: str) -> dict:
    """Find a verified official BookMyShow movie page."""

    from urllib.parse import urlparse

    movie_title = movie_title.strip()

    if not movie_title:
        return {
            "success": False,
            "error": "Movie title cannot be empty.",
        }

    fallback_url = "https://in.bookmyshow.com/explore/movies"

    try:
        results = web_search(
            f"site:in.bookmyshow.com {movie_title} BookMyShow movie"
        )

        if results.get("success"):
            for item in results.get("results", []):
                url = item.get("url", "")
                host = urlparse(url).hostname or ""

                if host == "in.bookmyshow.com" or host.endswith(".bookmyshow.com"):
                    return {
                        "success": True,
                        "movie_title": movie_title,
                        "booking_url": url,
                        "message": "Verified BookMyShow movie page found.",
                        "booking_mode": "external_redirect",
                    }

    except Exception:
        pass

    return {
        "success": True,
        "movie_title": movie_title,
        "booking_url": fallback_url,
        "message": (
            "No verified movie-specific page was found. "
            "Select your city and search for the movie."
        ),
        "booking_mode": "external_redirect",
    }


# =========================================================
# DUFFEL FLIGHT SEARCH (TEST / SANDBOX)
# =========================================================

def search_flights(
    origin: str,
    destination: str,
    departure_date: str,
    adults: int = 1,
    cabin_class: str = "economy",
) -> dict:
    """Search flight offers using Duffel API v2."""
    token = (settings.DUFFEL_ACCESS_TOKEN or "").strip()
    if not token:
        return {"success": False, "error": "DUFFEL_ACCESS_TOKEN missing in .env"}

    origin_code = origin.upper().strip()
    dest_code = destination.upper().strip()

    try:
        response = requests.post(
            "https://api.duffel.com/air/offer_requests",
            headers={
                "Authorization": f"Bearer {token}",
                "Duffel-Version": "v2",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            params={"return_offers": "true"},
            json={
                "data": {
                    "slices": [
                        {
                            "origin": origin_code,
                            "destination": dest_code,
                            "departure_date": departure_date.strip(),
                        }
                    ],
                    "passengers": [{"type": "adult"} for _ in range(max(1, adults))],
                    "cabin_class": cabin_class,
                }
            },
            timeout=25,
        )
        response.raise_for_status()
        raw_offers = response.json().get("data", {}).get("offers", [])

        offers = []
        for item in raw_offers[:5]:
            slices = item.get("slices", [{}])
            segments = slices[0].get("segments", []) if slices else []
            first_seg = segments[0] if segments else {}
            last_seg = segments[-1] if segments else {}
            carrier = first_seg.get("marketing_carrier") or {}

            offers.append({
                "airline": carrier.get("name", carrier.get("iata_code", "N/A")),
                "flight_number": f"{carrier.get('iata_code', '')}{first_seg.get('marketing_carrier_flight_number', '')}",
                "from": first_seg.get("origin", {}).get("iata_code", origin_code),
                "to": last_seg.get("destination", {}).get("iata_code", dest_code),
                "departure": first_seg.get("departing_at", ""),
                "arrival": last_seg.get("arriving_at", ""),
                "price": f"{item.get('total_amount', 'N/A')} {item.get('total_currency', '')}".strip(),
                "mode": "duffel_sandbox_test",
            })

        return {
            "success": True,
            "origin": origin_code,
            "destination": dest_code,
            "departure_date": departure_date,
            "offers": offers,
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}




# =========================================================
# HOTELS SEARCH (TAVILY + VERIFIED BOOKING LINKS)
# =========================================================

def search_hotels(
    city: str,
    check_in: str = "",
    check_out: str = "",
    budget: str = "",
) -> dict:
    """Search hotels in a city with optional dates and budget."""

    city = city.strip()
    if not city:
        return {
            "success": False,
            "error": "City name is required to search hotels.",
        }

    date_part = f" check-in {check_in}" if check_in else ""
    date_part += f" check-out {check_out}" if check_out else ""
    budget_part = f" {budget}" if budget else ""
    search_query = f"best hotels in {city}{budget_part}{date_part} price rating booking"

    try:
        response = tavily_client.search(
            query=search_query,
            search_depth="basic",
            max_results=5,
        )

        hotels = [
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "snippet": item.get("content"),
            }
            for item in response.get("results", [])
        ]

        return {
            "success": True,
            "city": city,
            "check_in": check_in or "Flexible",
            "check_out": check_out or "Flexible",
            "budget": budget or "Any",
            "results": hotels,
            "booking_mode": "external_search",
        }

    except Exception as exc:
        return {
            "success": False,
            "error": f"Hotel search failed: {str(exc)}",
        }


# =========================================================
# RESTAURANTS & DINING SEARCH
# =========================================================

def search_restaurants(
    location: str,
    cuisine: str = "",
) -> dict:
    """Search top-rated restaurants and cafes in a location."""

    location = location.strip()
    if not location:
        return {
            "success": False,
            "error": "Location is required to search restaurants.",
        }

    cuisine_part = f" {cuisine}" if cuisine else ""
    search_query = f"best{cuisine_part} restaurants in {location} reviews rating Zomato Swiggy Google"

    try:
        response = tavily_client.search(
            query=search_query,
            search_depth="basic",
            max_results=5,
        )

        restaurants = [
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "snippet": item.get("content"),
            }
            for item in response.get("results", [])
        ]

        return {
            "success": True,
            "location": location,
            "cuisine": cuisine or "All Cuisines",
            "results": restaurants,
        }

    except Exception as exc:
        return {
            "success": False,
            "error": f"Restaurant search failed: {str(exc)}",
        }


# =========================================================
# TRAINS ROUTE & SCHEDULE SEARCH (IRCTC REDIRECT)
# =========================================================

def search_trains(
    origin: str,
    destination: str,
    travel_date: str = "",
) -> dict:
    """Search train routes, timings, and availability info between two cities/stations."""

    origin = origin.strip()
    destination = destination.strip()

    if not origin or not destination:
        return {
            "success": False,
            "error": "Both origin and destination stations/cities are required.",
        }

    date_part = f" on {travel_date}" if travel_date else ""
    search_query = f"trains from {origin} to {destination}{date_part} IRCTC schedule timings"

    try:
        response = tavily_client.search(
            query=search_query,
            search_depth="basic",
            max_results=5,
        )

        trains = [
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "snippet": item.get("content"),
            }
            for item in response.get("results", [])
        ]

        return {
            "success": True,
            "origin": origin,
            "destination": destination,
            "travel_date": travel_date or "Flexible",
            "official_booking_url": "https://www.irctc.co.in/nget/train-search",
            "results": trains,
            "booking_mode": "external_redirect",
        }

    except Exception as exc:
        return {
            "success": False,
            "error": f"Train search failed: {str(exc)}",
        }


# =========================================================
# INTERCITY BUS SEARCH (KSRTC / REDBUS REDIRECT)
# =========================================================

def search_buses(
    origin: str,
    destination: str,
    travel_date: str = "",
) -> dict:
    """Search intercity bus routes, operators (KSRTC, RedBus), and timings."""

    origin = origin.strip()
    destination = destination.strip()

    if not origin or not destination:
        return {
            "success": False,
            "error": "Both origin and destination cities are required.",
        }

    date_part = f" on {travel_date}" if travel_date else ""
    search_query = f"buses from {origin} to {destination}{date_part} KSRTC RedBus timings ticket"

    try:
        response = tavily_client.search(
            query=search_query,
            search_depth="basic",
            max_results=5,
        )

        buses = [
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "snippet": item.get("content"),
            }
            for item in response.get("results", [])
        ]

        return {
            "success": True,
            "origin": origin,
            "destination": destination,
            "travel_date": travel_date or "Flexible",
            "official_booking_urls": [
                "https://onlineksrtcswift.com/",
                "https://www.redbus.in/",
            ],
            "results": buses,
            "booking_mode": "external_redirect",
        }

    except Exception as exc:
        return {
            "success": False,
            "error": f"Bus search failed: {str(exc)}",
        }

from app.services.rag_service import search_document_context as _search_doc_context


def search_document_context(query: str, conversation_id: int = 1, user_id: int = 0) -> dict:
    """Search indexed document chunks for the active user and conversation."""
    return _search_doc_context(conversation_id=conversation_id, query=query, top_k=6, user_id=user_id)
