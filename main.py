from pathlib import Path
from fastapi import FastAPI, Request, Depends, Cookie, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from database import engine, get_db, Base
import models
from auth import hash_password, verify_password
from datetime import datetime

Base.metadata.create_all(bind=engine)

app = FastAPI()
app.mount('/static', StaticFiles(directory='static'), name='static')
templates = Jinja2Templates(directory='templates')

# Вспомогательная функция для получения текущего пользователя
def get_current_user(request: Request, db: Session = Depends(get_db)):
    username = request.cookies.get('session_user')
    if not username:
        return None
    return db.query(models.User).filter_by(username=username).first()


@app.get('/', response_class=HTMLResponse)
async def index(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    posts = db.query(models.Post).order_by(models.Post.created_at.desc()).all()
    return templates.TemplateResponse(
        request=request,
        name='index.html',
        context={'user': user.username if user else None, 'posts': posts}
    )


@app.get('/register', response_class=HTMLResponse)
async def register_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name='register.html',
        context={'error': None}
    )

@app.post('/register')
async def register(request: Request, db: Session = Depends(get_db),
                   username: str = Form(...), password: str = Form(...)):
    existing = db.query(models.User).filter_by(username=username).first()
    if existing:
        return templates.TemplateResponse(
            request=request,
            name='register.html',
            context={'error': 'Пользователь уже существует'}
        )
    user = models.User(username=username, password=hash_password(password))
    db.add(user)
    db.commit()
    return RedirectResponse('/login', status_code=302)


@app.get('/login', response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name='login.html',
        context={'error': None}
    )

@app.post('/login')
async def login(request: Request, db: Session = Depends(get_db),
                username: str = Form(...), password: str = Form(...)):
    user = db.query(models.User).filter_by(username=username).first()
    if not user or not verify_password(password, user.password):
        return templates.TemplateResponse(
            request=request,
            name='login.html',
            context={'error': 'Неверный логин или пароль'}
        )
    response = RedirectResponse('/', status_code=302)
    response.set_cookie('session_user', username)
    return response

@app.get('/logout')
async def logout():
    response = RedirectResponse('/', status_code=302)
    response.delete_cookie('session_user')
    return response


@app.get('/posts/new', response_class=HTMLResponse)
async def create_post_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse('/login', status_code=302)
    return templates.TemplateResponse(
        request=request,
        name='post_create.html',
        context={'user': user.username, 'error': None}
    )

@app.post('/posts/new')
async def create_post(request: Request, db: Session = Depends(get_db),
                      title: str = Form(...), body: str = Form(...)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse('/login', status_code=302)
    
    if not title or not body:
        return templates.TemplateResponse(
            request=request,
            name='create_post.html',
            context={'user': user.username, 'error': 'Заполните все поля'}
        )
    
    post = models.Post(
        title=title,
        body=body,
        author_id=user.id,
        created_at=datetime.now()
    )
    db.add(post)
    db.commit()
    return RedirectResponse('/', status_code=302)


@app.get('/posts/{post_id}', response_class=HTMLResponse)
async def view_post(request: Request, post_id: int, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    post = db.query(models.Post).filter_by(id=post_id).first()
    
    if not post:
        raise HTTPException(status_code=404, detail="Пост не найден")
    
    author = db.query(models.User).filter_by(id=post.author_id).first()
    is_author = user and user.id == post.author_id
    
    return templates.TemplateResponse(
        request=request,
        name='post_view.html',
        context={
            'user': user.username if user else None,
            'post': post,
            'author': author,
            'is_author': is_author
        }
    )


@app.get('/posts/{post_id}/edit', response_class=HTMLResponse)
async def edit_post_page(request: Request, post_id: int, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse('/login', status_code=302)
    
    post = db.query(models.Post).filter_by(id=post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Пост не найден")
    
    if post.author_id != user.id:
        raise HTTPException(status_code=403, detail="Нет доступа")
    
    return templates.TemplateResponse(
        request=request,
        name='post_edit.html',
        context={'user': user.username, 'post': post, 'error': None}
    )

@app.post('/posts/{post_id}/edit')
async def edit_post(request: Request, post_id: int, db: Session = Depends(get_db),
                    title: str = Form(...), body: str = Form(...)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse('/login', status_code=302)
    
    post = db.query(models.Post).filter_by(id=post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Пост не найден")
    
    if post.author_id != user.id:
        raise HTTPException(status_code=403, detail="Нет доступа")
    
    if not title or not body:
        return templates.TemplateResponse(
            request=request,
            name='edit_post.html',
            context={'user': user.username, 'post': post, 'error': 'Заполните все поля'}
        )
    
    post.title = title
    post.body = body
    db.commit()
    return RedirectResponse(f'/posts/{post_id}', status_code=302)


@app.post('/posts/{post_id}/delete')
async def delete_post(request: Request, post_id: int, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse('/login', status_code=302)
    
    post = db.query(models.Post).filter_by(id=post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Пост не найден")
    
    if post.author_id != user.id:
        raise HTTPException(status_code=403, detail="Нет доступа")
    
    db.delete(post)
    db.commit()
    return RedirectResponse('/', status_code=302)