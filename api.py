"""Optional read-only HTTP interface for the existing SQLite directory."""
import csv
from contextlib import asynccontextmanager
from io import StringIO
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import Response

import database as db
from matching import filter_matches, rank


@asynccontextmanager
async def lifespan(app):
    db.initialize()
    yield


app = FastAPI(title="FounderReach Directory API", version="1.0", lifespan=lifespan)


def directory_filters(industry: str = "", location: str = "", skill: str = "", role: str = "",
                      email_status: str = "", data_confidence: str = "", search: str = ""):
    if email_status and email_status not in db.CONTACT_STATUSES:
        raise HTTPException(422, "Unsupported email status.")
    if data_confidence and data_confidence not in db.CONFIDENCE:
        raise HTTPException(422, "Unsupported data confidence.")
    return dict(industry=industry, location=location, skill=skill, role=role, email_status=email_status,
                data_confidence=data_confidence, search=search.strip())


Filters = Annotated[dict, Depends(directory_filters)]


def filtered_rows(filters):
    return filter_matches([{**row, "score": 0} for row in db.all_startups()], **filters)


def selected_fields(row, fields):
    return {field: row[field] for field in fields}


def founder_response(founder):
    output = dict(founder)
    if output["email_status"] not in ("PUBLICLY_LISTED", "VERIFIED"):
        output["founder_email"] = ""
    return output


def csv_text(rows):
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=db.STARTUP_FIELDS)
    writer.writeheader()
    for row in rows:
        writer.writerow({
            field: "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value
            for field, value in row.items()
        })
    return output.getvalue()


@app.get("/api/startups")
def list_startups(filters: Filters):
    return [selected_fields(row, db.STARTUP_FIELDS) for row in filtered_rows(filters)]


@app.get("/api/startups/export")
def export_startups(filters: Filters):
    return Response(csv_text(list_startups(filters)), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="startups.csv"'})


@app.get("/api/startups/{startup_id}")
def startup_detail(startup_id: str):
    company = next((row for row in db.companies() if row["startup_id"] == startup_id), None)
    if company is None:
        raise HTTPException(404, "Startup not found.")
    return {**company, "founders": [founder_response(row) for row in db.founders()
                                   if row["startup_id"] == startup_id],
            "sources": db.sources_for(startup_id)}


@app.get("/api/founders")
def list_founders(filters: Filters):
    ids = {row["founder_id"] for row in filtered_rows(filters)}
    return [founder_response(row) for row in db.founders() if row["founder_id"] in ids]


@app.get("/api/founders/recommendations")
def recommendations(
    filters: Filters, skills: str = "", technologies: str = "", roles: str = "",
    industries: str = "", locations: str = "", experience: str = "", internships: str = "",
    projects: str = "", minimum: Annotated[int, Query(ge=0, le=100)] = 0,
):
    candidate = dict(skills=skills, technologies=technologies, roles=roles, industries=industries,
                     locations=locations, experience=experience, internships=internships, projects=projects)
    ranked = rank(candidate, db.all_startups())
    return [selected_fields(row, ("startup_id", "startup_name", "founder_id", "founder_name", "score",
                                  "components", "matching_skills", "missing_skills", "reasons"))
            for row in filter_matches(ranked, minimum=minimum, **filters)]


@app.get("/api/founders/{founder_id}")
def founder_detail(founder_id: str):
    founder = next((row for row in db.founders() if row["founder_id"] == founder_id), None)
    if founder is None:
        raise HTTPException(404, "Founder not found.")
    return {**founder_response(founder), "sources": db.sources_for(founder["startup_id"], founder_id)}
