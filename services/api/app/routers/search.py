
from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session

from findback_common.config import get_settings
from findback_common.db import get_session
from findback_common.orm import User

from ..audit import audit
from ..recognition_client import detect_faces
from ..schemas import SearchFace, SearchHit
from ..security import OPERATOR

router = APIRouter(prefix="/search", tags=["search"])
cfg = get_settings()

SQL = text("""
    SELECT p.id, p.person_code, p.full_name, MAX(1 - (pp.embedding <=> CAST(:emb AS vector))) AS sim
    FROM person_photos pp JOIN persons p ON p.id = pp.person_id
    GROUP BY p.id ORDER BY sim DESC LIMIT 3
""")


@router.post("/photo", response_model=list[SearchFace])
def search_photo(file: UploadFile = File(...), s: Session = Depends(get_session),
                 user: User = Depends(OPERATOR)):
    faces = detect_faces(file.file.read(), file.filename or "img.jpg")
    out = []
    for f in faces:
        vec = "[" + ",".join(map(str, f["embedding"])) + "]"
        hits = [SearchHit(person_id=r.id, person_code=r.person_code, full_name=r.full_name,
                          similarity=round(float(r.sim), 4), is_match=float(r.sim) >= cfg.match_threshold)
                for r in s.execute(SQL, {"emb": vec})]
        out.append(SearchFace(bbox=f["bbox"], quality=f["quality"], hits=hits))
    audit(s, user, "search.photo", None, None, faces=len(faces))
    return out