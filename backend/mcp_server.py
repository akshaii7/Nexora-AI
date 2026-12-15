import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from mcp.server.mcpserver import MCPServer

from app.agents.tools import (
    web_search,
    movie_search,
    now_playing_movies,
    discover_movies,
    discover_movies_filtered,
    malayalam_movies,
    movie_details,
    movie_credits,
    movie_videos,
    bookmyshow_movie_redirect,
    search_flights,
    search_hotels,
    search_restaurants,
    search_trains,
    search_buses,
)

mcp = MCPServer("Nexora AI Unified MCP Server")


@mcp.tool()
def nexora_web_search(query: str) -> dict:
    """Search the live web for real-time news, weather, and general information."""
    return web_search(query)


@mcp.tool()
def nexora_movie_search(title: str) -> dict:
    """Search for movies by title using TMDB."""
    return movie_search(title)


@mcp.tool()
def nexora_now_playing_movies() -> dict:
    """Get movies currently playing in theatres."""
    return now_playing_movies()


@mcp.tool()
def nexora_discover_movies(category: str = "popular") -> dict:
    """Discover movies by category: 'popular' or 'upcoming'."""
    return discover_movies(category)


@mcp.tool()
def nexora_filtered_movies(language_code: str | None = None, category: str = "latest") -> dict:
    """Discover movies filtered by ISO language code (en, hi, ta, te, ml) and category (latest, popular, top_rated)."""
    return discover_movies_filtered(language_code=language_code, category=category)


@mcp.tool()
def nexora_malayalam_movies(category: str = "latest") -> dict:
    """Get Malayalam movies by category: 'latest', 'popular', or 'top_rated'."""
    return malayalam_movies(category)


@mcp.tool()
def nexora_movie_details(movie_id: int) -> dict:
    """Get detailed information, runtime, budget, and ratings for a TMDB movie ID."""
    return movie_details(movie_id)


@mcp.tool()
def nexora_movie_credits(movie_id: int) -> dict:
    """Get cast and crew details for a TMDB movie ID."""
    return movie_credits(movie_id)


@mcp.tool()
def nexora_movie_videos(movie_id: int) -> dict:
    """Get trailers and teasers for a TMDB movie ID."""
    return movie_videos(movie_id)


@mcp.tool()
def nexora_bookmyshow_redirect(movie_title: str) -> dict:
    """Verify a movie on TMDB and generate an official BookMyShow listing redirect link."""
    search_res = movie_search(movie_title)
    if not search_res.get("success") or not search_res.get("results"):
        return {"success": False, "error": f"Movie not found on TMDB: {movie_title}"}
    verified_title = search_res["results"][0].get("title") or movie_title
    redirect_res = bookmyshow_movie_redirect(verified_title)
    redirect_res["tmdb_movie_id"] = search_res["results"][0].get("id")
    redirect_res["tmdb_verified"] = True
    return redirect_res


@mcp.tool()
def nexora_search_flights(origin: str, destination: str, departure_date: str) -> dict:
    """Search flight offers using 3-letter IATA airport codes (e.g., COK, DXB) and YYYY-MM-DD date."""
    return search_flights(origin=origin.upper(), destination=destination.upper(), departure_date=departure_date)


@mcp.tool()
def nexora_search_hotels(city: str, check_in: str = "", check_out: str = "", budget: str = "") -> dict:
    """Search hotels in a city with optional check-in/out dates and budget preference."""
    return search_hotels(city=city, check_in=check_in, check_out=check_out, budget=budget)


@mcp.tool()
def nexora_search_restaurants(location: str, cuisine: str = "") -> dict:
    """Search top-rated restaurants and dining spots in a location."""
    return search_restaurants(location=location, cuisine=cuisine)


@mcp.tool()
def nexora_search_trains(origin: str, destination: str, travel_date: str = "") -> dict:
    """Search train schedules between stations/cities and get the official IRCTC booking link."""
    return search_trains(origin=origin, destination=destination, travel_date=travel_date)


@mcp.tool()
def nexora_search_buses(origin: str, destination: str, travel_date: str = "") -> dict:
    """Search intercity bus routes and get official KSRTC Swift and RedBus booking links."""
    return search_buses(origin=origin, destination=destination, travel_date=travel_date)


if __name__ == "__main__":
    mcp.run()
