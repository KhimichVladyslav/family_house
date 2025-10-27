from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from .db import init_db, stats_period
from .config import get_settings
app=FastAPI(title="BookingBot PRO API")
settings=get_settings(); templates=Jinja2Templates(directory="app/templates"); security=HTTPBasic()
@app.on_event("startup")
async def startup(): init_db()
@app.get("/health") def health(): return {"status":"ok"}
def check_basic_auth(creds: HTTPBasicCredentials = Depends(security)):
    u,p=settings.ADMIN_USERNAME, settings.ADMIN_PASSWORD
    if not u or not p or creds.username!=u or creds.password!=p:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized", headers={"WWW-Authenticate":"Basic"})
    return True
@app.get("/admin", response_class=HTMLResponse)
def admin(request: Request, _ok: bool = Depends(check_basic_auth)):
    month=stats_period("month"); week=stats_period("week")
    def flat(d): return [{"apartment":k, **v} for k,v in d["per_apartment"].items()]
    return templates.TemplateResponse("admin.html", {"request":request,"month":month,"week":week,"month_rows":flat(month),"week_rows":flat(week)})
