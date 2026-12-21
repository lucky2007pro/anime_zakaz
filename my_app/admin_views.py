from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import user_passes_test
from django.contrib import messages
from django.http import JsonResponse
from django.urls import reverse
from .models import *
from django.db.models import F, Q, Max, Count
from django.utils import timezone as tz_utils
from django.db.models import F, Q, Max
from .admin_access import SECTIONS, SECTION_KEYS
from datetime import timedelta
from collections import defaultdict

from django.db import transaction
from .views import BST_STAGES
from django.db.models import Case, When, Value, IntegerField
import re
import html as html_lib
import urllib.request
from urllib.parse import urlparse


_PIN_HOSTS = ('pin.it', 'pinterest.com', 'pinimg.com')


def is_admin(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser or user.is_admin_user)

def is_main_admin(user):
    """Faqat asosiy admin (id=1)"""
    return user.is_authenticated and user.id == 1

def is_super_admin(user):
    return user.is_authenticated and user.is_superuser


def _is_ajax(request):
    return request.headers.get('x-requested-with') == 'XMLHttpRequest'


@user_passes_test(is_admin, login_url='/')
def admin_dashboard(request):
    today = tz_utils.localdate()
    yesterday = today - timedelta(days=1)

    def day_stats(qs, field):
        """Jami / bugun / kecha sonini qaytaradi"""
        return {
            'total': qs.count(),
            'today': qs.filter(**{f'{field}__date': today}).count(),
            'yesterday': qs.filter(**{f'{field}__date': yesterday}).count(),
        }

    context = {
        'total_animes': Movie.objects.count(),
        'total_episodes': MovieEpisode.objects.count(),
        'total_genres': Category.objects.count(),

        # Jami / bugun / kecha
        'users_stats': day_stats(CustomUser.objects.all(), 'date_joined'),
        'messages_stats': day_stats(ChatMessage.objects.all(), 'created_at'),
        'comments_stats': day_stats(MovieComment.objects.all(), 'created_at'),

        'total_receipts': SubscriptionReceipt.objects.filter(is_approved=False, is_rejected=False).count(),
        'latest_animes': Movie.objects.all().order_by('-created_at')[:5],
        'latest_users': CustomUser.objects.all().order_by('-date_joined')[:5],
        'latest_messages': ChatMessage.objects.all().order_by('-created_at')[:10],
        'latest_topics': SubscriptionReceipt.objects.all().order_by('-created_at')[:5],
    }
    return render(request, 'custom_admin/dashboard.html', context)

@user_passes_test(is_super_admin, login_url='/')
def admin_users(request):
    users = CustomUser.objects.all().order_by('-date_joined')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Foydalanuvchilar',
        'items': users,
        'type': 'user'
    })


@user_passes_test(is_super_admin, login_url='/')
def admin_user_role(request, user_id):
    if request.method != 'POST':
        return redirect('admin_users')

    user = get_object_or_404(CustomUser, id=user_id)
    role = request.POST.get('role', '')
    value = request.POST.get('value', '0') == '1'

    if user == request.user and not value and role in {'superuser', 'staff'}:
        messages.error(request, 'O‘zingizning asosiy admin vakolatingizni shu yerda olib tashlay olmaysiz.')
        return redirect('admin_users')

    if role == 'content_admin':
        user.is_admin_user = value
        if value:
            user.is_active = True
    elif role == 'staff':
        user.is_staff = value
        if value:
            user.is_active = True
    elif role == 'superuser':
        if request.user.is_superuser:
            user.is_superuser = value
            if value:
                user.is_staff = True
                user.is_admin_user = True
                user.is_active = True
        else:
            messages.error(request, 'Superadmin vakolati faqat superadmin tomonidan o‘zgartiriladi.')
            return redirect('admin_users')
    else:
        messages.error(request, 'Noto‘g‘ri rol turi.')
        return redirect('admin_users')

    if role != 'superuser':
        user.is_superuser = user.is_superuser and request.user.is_superuser

    user.save(update_fields=['is_admin_user', 'is_staff', 'is_superuser', 'is_active'])
    messages.success(request, f"{user.username} uchun vakolatlar yangilandi.")
    return redirect('admin_users')


@user_passes_test(is_admin, login_url='/')
def admin_movies(request):
    movies = Movie.objects.all().order_by('-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Animelar',
        'items': movies,
        'type': 'movie'
    })


@user_passes_test(is_admin, login_url='/')
def admin_genres(request):
    genres = Category.objects.all().order_by('-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Janrlar',
        'items': genres,
        'type': 'genre'
    })


@user_passes_test(is_admin, login_url='/')
def admin_chat(request):
    messages_qs = ChatMessage.objects.all().order_by('-created_at')[:50]
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Chat xabarlari',
        'items': messages_qs,
        'type': 'chat'
    })


@user_passes_test(is_admin, login_url='/')
def admin_movie_form(request, pk=None):
    movie = get_object_or_404(Movie, pk=pk) if pk else None
    genres = Category.objects.all()
    if request.method == 'POST':
        title = request.POST.get('title')
        desc = request.POST.get('description')
        cat_id = request.POST.get('category')
        vid_url = request.POST.get('video_url')
        tg_link = request.POST.get('telegram_link')
        is_home_featured = request.POST.get('is_home_featured') == 'on'
        minimum_tier = request.POST.get('minimum_tier', 'basic')
        release_year = request.POST.get('release_year', '').strip()
        rating = request.POST.get('rating', '').strip()
        try:
            home_featured_order = int(request.POST.get('home_featured_order', 0) or 0)
        except (TypeError, ValueError):
            home_featured_order = 0
        image = request.FILES.get('image')
        video_file = request.FILES.get('video_file')
        hero_media = request.FILES.get('hero_media')

        if not movie:
            movie = Movie()

        movie.title = title
        movie.description = desc
        movie.video_url = vid_url
        movie.telegram_link = tg_link
        movie.release_year = release_year
        movie.is_home_featured = is_home_featured
        movie.rating = rating or None
        movie.minimum_tier = minimum_tier
        if minimum_tier in ['premium', 'vip']:
            movie.is_premium = True
        else:
            movie.is_premium = False
        movie.home_featured_order = home_featured_order
        if cat_id:
            movie.category = Category.objects.get(id=cat_id)
        if image:
            movie.image = image
        if video_file:
            movie.video_file = video_file
        if hero_media:
            movie.hero_media = hero_media

        try:
            movie.save()
        except Exception:
            err_msg = "Fayl yuklanmadi. Rasm yoki video formatini tekshirib, qayta urinib ko'ring."
            if _is_ajax(request):
                return JsonResponse({'ok': False, 'error': err_msg}, status=400)
            messages.error(request, err_msg)
            return render(request, 'custom_admin/movie_form.html', {'movie': movie, 'genres': genres})

        if _is_ajax(request):
            return JsonResponse({'ok': True, 'redirect_url': reverse('admin_movies')})

        messages.success(request, "Anime muvaffaqiyatli saqlandi!")
        return redirect('admin_movies')

    return render(request, 'custom_admin/movie_form.html', {'movie': movie, 'genres': genres})


@user_passes_test(is_admin, login_url='/')
def admin_movie_delete(request, pk):
    movie = get_object_or_404(Movie, pk=pk)
    movie.delete()
    messages.success(request, "Anime o'chirildi!")
    return redirect('admin_movies')


@user_passes_test(is_admin, login_url='/')
def admin_episodes(request):
    """Animelar ro'yxati (kategoriyalar) — har birida nechta qism borligi bilan"""
    q = request.GET.get('q', '').strip()

    movies = Movie.objects.all().order_by('title')
    if q:
        movies = movies.filter(title__icontains=q)

    counts = {
        row['movie_id']: row['total']
        for row in MovieEpisode.objects.values('movie_id').annotate(total=Count('id'))
    }

    movies = list(movies)
    for m in movies:
        m.ep_count = counts.get(m.id, 0)

    return render(request, 'custom_admin/episode_animes.html', {
        'page_title': 'Qismlar (Epizodlar)',
        'movies': movies,
        'q': q,
        'total_episodes': sum(counts.values()),
    })


@user_passes_test(is_admin, login_url='/')
def admin_episode_anime(request, movie_id):
    """Bitta anime uchun yuklangan qismlar"""
    movie = get_object_or_404(Movie, pk=movie_id)
    episodes_qs = (
        MovieEpisode.objects.filter(movie=movie)
        .select_related('movie')
        .order_by('episode_number', 'id')
    )
    return render(request, 'custom_admin/list_base.html', {
        'page_title': f'{movie.title} — Qismlar ({episodes_qs.count()})',
        'items': episodes_qs,
        'type': 'episode',
        'add_url': f"{reverse('admin_episode_form')}?movie={movie.id}",
        'back_url': reverse('admin_episodes'),
    })



def _episode_map():
    """
    {movie_id: [{'id': episode_id, 'n': qism_raqami}, ...]}
    Formadagi avto-raqam va ogohlantirishlar uchun.
    """
    data = defaultdict(list)
    rows = MovieEpisode.objects.values_list('id', 'movie_id', 'episode_number').order_by('episode_number', 'id')
    for ep_id, m_id, num in rows:
        try:
            n = int(num)
        except (TypeError, ValueError):
            continue
        data[str(m_id)].append({'id': ep_id, 'n': n})
    return dict(data)


@user_passes_test(is_admin, login_url='/')
def admin_episode_form(request, pk=None):
    episode = get_object_or_404(MovieEpisode, pk=pk) if pk else None
    movies = Movie.objects.all().order_by('-created_at')
    episode_map = _episode_map()

    def form_context():
        selected = (
                request.POST.get('movie')
                or (episode.movie_id if episode is not None and episode.movie_id else '')
                or request.GET.get('movie', '')
        )
        return {
            'episode': episode,
            'movies': movies,
            'episode_map': episode_map,
            'selected_movie_id': selected,
        }

    def fail(err_msg):
        if _is_ajax(request):
            return JsonResponse({'ok': False, 'error': err_msg}, status=400)
        messages.error(request, err_msg)
        return render(request, 'custom_admin/episode_form.html', form_context())

    if request.method == 'POST':
        movie_id = request.POST.get('movie')
        ep_num = request.POST.get('episode_number')
        title = request.POST.get('title')
        vid_url = request.POST.get('video_url')
        description = request.POST.get('description')
        intro_time = request.POST.get('intro_time')
        video_file = request.FILES.get('video_file')

        # --- Tekshiruvlar (saqlashdan oldin) ---
        if not movie_id or not str(movie_id).isdigit():
            return fail("Anime tanlanmadi! Avval animeni tanlang.")

        try:
            ep_num_int = int(ep_num)
        except (TypeError, ValueError):
            ep_num_int = 0
        if ep_num_int < 1:
            return fail("Qism raqami noto'g'ri kiritildi.")

        movie_obj = get_object_or_404(Movie, id=movie_id)

        # Shu animeda boshqa qismlar (tahrirda o'zi hisobga olinmaydi)
        others = MovieEpisode.objects.filter(movie_id=movie_obj.id)
        if episode is not None:
            others = others.exclude(pk=episode.pk)

        # 1) Takroriy qism — saqlanmaydi
        if others.filter(episode_number=ep_num_int).exists():
            return fail(f"Bu animada {ep_num_int}-qism allaqachon mavjud! Boshqa raqam kiriting.")

        # 2) Tartib buzilishi — saqlanadi, lekin ogohlantiriladi
        last_number = others.aggregate(m=Max('episode_number'))['m'] or 0

        if not episode:
            episode = MovieEpisode()

        episode.movie = movie_obj
        episode.episode_number = ep_num_int
        episode.title = title
        episode.video_url = vid_url
        episode.description = description
        episode.intro_time = intro_time
        if video_file:
            episode.video_file = video_file

        try:
            episode.save()
        except Exception:
            return fail("Video yuklanmadi. Video URL kiriting yoki to'g'ri video formatini yuklang.")

        if ep_num_int > last_number + 1:
            first_missing = last_number + 1
            if ep_num_int - first_missing == 1:
                missing_text = f"{first_missing}"
            else:
                missing_text = f"{first_missing}–{ep_num_int - 1}"
            messages.warning(
                request,
                f"Diqqat: {ep_num_int}-qism saqlandi, lekin {missing_text}-qism(lar) yo'q. "
                f"Qismlar tartibi buzilgan!"
            )

        if _is_ajax(request):
            return JsonResponse({'ok': True, 'redirect_url': reverse('admin_episodes')})

        messages.success(request, "Qism muvaffaqiyatli saqlandi!")
        return redirect('admin_episodes')

    return render(request, 'custom_admin/episode_form.html', form_context())


@user_passes_test(is_admin, login_url='/')
def admin_episode_delete(request, pk):
    episode = get_object_or_404(MovieEpisode, pk=pk)
    movie_id = episode.movie_id
    episode.delete()
    messages.success(request, "Qism o'chirildi!")
    return redirect('admin_episode_anime', movie_id=movie_id)

@user_passes_test(is_admin, login_url='/')
def admin_genre_form(request, pk=None):
    genre = get_object_or_404(Category, pk=pk) if pk else None
    if request.method == 'POST':
        name = request.POST.get('name')
        if not genre:
            genre = Category()
        genre.name = name
        genre.save()
        messages.success(request, "Janr muvaffaqiyatli saqlandi!")
        return redirect('admin_genres')
    return render(request, 'custom_admin/genre_form.html', {'genre': genre})


@user_passes_test(is_admin, login_url='/')
def admin_genre_delete(request, pk):
    genre = get_object_or_404(Category, pk=pk)
    genre.delete()
    messages.success(request, "Janr o'chirildi!")
    return redirect('admin_genres')


@user_passes_test(is_admin, login_url='/')
def admin_message_edit(request, pk):
    msg = get_object_or_404(ChatMessage, pk=pk)
    if request.method == 'POST':
        new_message = request.POST.get('message')
        if new_message:
            msg.message = new_message
            msg.edited = True
            msg.save()
            messages.success(request, "Xabar muvaffaqiyatli tahrirlandi!")
            return redirect('admin_chat')

    return render(request, 'custom_admin/message_form.html', {'message': msg})


@user_passes_test(is_admin, login_url='/')
def admin_message_delete(request, pk):
    msg = get_object_or_404(ChatMessage, pk=pk)
    msg.delete()
    messages.success(request, "Xabar o'chirildi!")
    return redirect('admin_chat')


@user_passes_test(is_super_admin, login_url='/')
def admin_subscriptions(request):
    receipts = SubscriptionReceipt.objects.all().order_by('-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Obuna So\'rovlari',
        'items': receipts,
        'type': 'receipt',
    })


@user_passes_test(is_super_admin, login_url='/')
def admin_subscription_action(request, pk, action):
    from datetime import timedelta
    from django.utils import timezone
    receipt = get_object_or_404(SubscriptionReceipt, pk=pk)
    if action == 'approve':
        receipt.is_approved = True
        receipt.is_rejected = False

        vip_user, created = VipUser.objects.get_or_create(user=receipt.user)
        if not vip_user.is_vip or not vip_user.vip_expire:
            vip_user.vip_expire = timezone.now()

        # current time is less than expire then add to it, else add to now
        start_time = max(timezone.now(), vip_user.vip_expire) if vip_user.is_vip else timezone.now()

        if receipt.plan == '1_month':
            vip_user.vip_expire = start_time + timedelta(days=30)
            if vip_user.tier == 'basic':
                vip_user.tier = 'premium'
        else:
            vip_user.vip_expire = start_time + timedelta(days=365)
            vip_user.tier = 'vip'

        vip_user.is_vip = True
        vip_user.save()
        receipt.save()
        messages.success(request, f"{receipt.user.username} ga VIP vaqti qo'shildi! ({receipt.plan})")

    elif action == 'reject':
        receipt.is_approved = False
        receipt.is_rejected = True
        receipt.save()
        messages.error(request, f"{receipt.user.username} obunasi rad etildi!")

    return redirect('admin_subscriptions')


@user_passes_test(is_admin, login_url='/')
def admin_avatars(request):
    avatars = ProfileAvatar.objects.all().order_by('-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Profil Rasmlari (Avatarlar)',
        'items': avatars,
        'type': 'avatar',
    })


@user_passes_test(is_admin, login_url='/')
def admin_avatar_form(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        image = request.FILES.get('image')
        if image:
            ProfileAvatar.objects.create(name=name, image=image)
            messages.success(request, "Avatar muvaffaqiyatli saqlandi!")
        else:
            messages.error(request, "Rasm kiritilmadi!")
        return redirect('admin_avatars')

    return render(request, 'custom_admin/avatar_form.html')


@user_passes_test(is_admin, login_url='/')
def admin_avatar_delete(request, pk):
    avatar = get_object_or_404(ProfileAvatar, pk=pk)
    avatar.delete()
    messages.success(request, "Avatar o'chirildi!")
    return redirect('admin_avatars')


@user_passes_test(is_admin, login_url='/')
def admin_comments(request):
    comments_qs = MovieComment.objects.select_related('movie', 'user').all().order_by('-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Animelarga izohlar',
        'items': comments_qs,
        'type': 'comment'
    })


@user_passes_test(is_admin, login_url='/')
def admin_comment_edit(request, pk):
    comment = get_object_or_404(MovieComment, pk=pk)
    if request.method == 'POST':
        new_text = request.POST.get('text')
        if new_text:
            comment.text = new_text
            comment.save()
            messages.success(request, "Izoh muvaffaqiyatli tahrirlandi!")
            return redirect('admin_comments')

    return render(request, 'custom_admin/comment_form.html', {'comment': comment})


@user_passes_test(is_admin, login_url='/')
def admin_comment_delete(request, pk):
    comment = get_object_or_404(MovieComment, pk=pk)
    comment.delete()
    messages.success(request, "Izoh o'chirildi!")
    return redirect('admin_comments')


# =======================
# ANIME SCHEDULE
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_schedule(request):
    schedules = AnimeSchedule.objects.all().order_by('order', '-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Anime Jadvali',
        'items': schedules,
        'type': 'schedule'
    })


@user_passes_test(is_admin, login_url='/')
def admin_schedule_form(request, pk=None):
    schedule = get_object_or_404(AnimeSchedule, pk=pk) if pk else None
    if request.method == 'POST':
        if not schedule:
            schedule = AnimeSchedule()
        schedule.name = request.POST.get('name', '').strip()
        schedule.subtitle = request.POST.get('subtitle', '').strip()
        schedule.image_url = request.POST.get('image_url', '').strip()
        schedule.day = request.POST.get('day', '')
        schedule.fandub = request.POST.get('fandub', 'AniBest').strip()
        schedule.watch_url = request.POST.get('watch_url', '').strip()
        schedule.is_active = request.POST.get('is_active') == 'on'
        try:
            schedule.episode_number = int(request.POST.get('episode_number', 1))
            schedule.order = int(request.POST.get('order', 0))
        except (TypeError, ValueError):
            schedule.episode_number = 1
            schedule.order = 0
        schedule.save()
        messages.success(request, "Jadval muvaffaqiyatli saqlandi!")
        return redirect('admin_schedule')
    return render(request, 'custom_admin/schedule_form.html', {
        'schedule': schedule,
        'day_choices': AnimeSchedule.DAY_CHOICES,
    })


@user_passes_test(is_admin, login_url='/')
def admin_schedule_delete(request, pk):
    schedule = get_object_or_404(AnimeSchedule, pk=pk)
    schedule.delete()
    messages.success(request, "Jadval o'chirildi!")
    return redirect('admin_schedule')


# =======================
# STORY
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_stories(request):
    stories = Story.objects.all().order_by('-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Storylar',
        'items': stories,
        'type': 'story'
    })


@user_passes_test(is_admin, login_url='/')
def admin_story_form(request, pk=None):
    story = get_object_or_404(Story, pk=pk) if pk else None
    if request.method == 'POST':
        if not story:
            story = Story()
        story.title = request.POST.get('title', '').strip()
        story.description = request.POST.get('description', '').strip()
        story.link = request.POST.get('link', '').strip() or None
        story.is_active = request.POST.get('is_active') == 'on'

        expires_at = request.POST.get('expires_at', '').strip()
        if expires_at:
            from django.utils.dateparse import parse_datetime
            story.expires_at = parse_datetime(expires_at)
        else:
            story.expires_at = None

        if request.FILES.get('image'):
            story.image = request.FILES['image']
        if request.FILES.get('video'):
            story.video = request.FILES['video']

        story.save()
        messages.success(request, "Story muvaffaqiyatli saqlandi!")
        return redirect('admin_stories')
    return render(request, 'custom_admin/story_form.html', {'story': story})


@user_passes_test(is_admin, login_url='/')
def admin_story_delete(request, pk):
    story = get_object_or_404(Story, pk=pk)
    story.delete()
    messages.success(request, "Story o'chirildi!")
    return redirect('admin_stories')


@user_passes_test(is_admin, login_url='/')
def admin_story_views(request, pk):
    story = get_object_or_404(Story, pk=pk)
    views = StoryView.objects.filter(story=story).select_related('user').order_by('-viewed_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': f'"{story.title}" — Ko\'rishlar',
        'items': views,
        'type': 'storyview'
    })


# =======================
# ANIME NEWS
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_news(request):
    news_list = AnimeNews.objects.all().order_by('-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Yangiliklar',
        'items': news_list,
        'type': 'news'
    })


@user_passes_test(is_admin, login_url='/')
def admin_news_form(request, pk=None):
    news = get_object_or_404(AnimeNews, pk=pk) if pk else None
    if request.method == 'POST':
        if not news:
            news = AnimeNews()
        news.title = request.POST.get('title', '').strip()
        news.description = request.POST.get('description', '').strip()
        news.link = request.POST.get('link', '').strip() or None
        news.author = request.user

        if request.FILES.get('image'):
            news.image = request.FILES['image']
        if request.FILES.get('video'):
            news.video = request.FILES['video']

        news.save()
        messages.success(request, "Yangilik muvaffaqiyatli saqlandi!")
        return redirect('admin_news')
    return render(request, 'custom_admin/news_form.html', {'news': news})


@user_passes_test(is_admin, login_url='/')
def admin_news_delete(request, pk):
    news = get_object_or_404(AnimeNews, pk=pk)
    news.delete()
    messages.success(request, "Yangilik o'chirildi!")
    return redirect('admin_news')


@user_passes_test(is_admin, login_url='/')
def admin_news_likes(request, pk):
    news = get_object_or_404(AnimeNews, pk=pk)
    likes = NewsLike.objects.filter(news=news).select_related('user').order_by('-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': f'"{news.title}" — Likelar ({likes.count()})',
        'items': likes,
        'type': 'newslike'
    })


# =======================
# ANIME SECTION ITEM (Kunlik anime / Anime film)
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_sections(request):
    items = AnimeSectionItem.objects.select_related('movie').order_by('section', 'order')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': "Kategoriya bo'limlari (Kunlik/Film)",
        'items': items,
        'type': 'section'
    })


@user_passes_test(is_admin, login_url='/')
def admin_section_form(request, pk=None):
    item = get_object_or_404(AnimeSectionItem, pk=pk) if pk else None
    movies = Movie.objects.all().order_by('title')
    if request.method == 'POST':
        if not item:
            item = AnimeSectionItem()
        item.section = request.POST.get('section', 'daily')
        movie_id = request.POST.get('movie')
        try:
            item.order = int(request.POST.get('order', 0))
        except (TypeError, ValueError):
            item.order = 0

        if movie_id:
            item.movie = Movie.objects.get(id=movie_id)

        try:
            item.save()
        except Exception:
            messages.error(request, "Bu anime shu bo'limda allaqachon mavjud yoki xatolik yuz berdi.")
            return render(request, 'custom_admin/section_form.html', {
                'item': item,
                'movies': movies,
                'section_choices': AnimeSectionItem.SECTION_CHOICES,
            })

        messages.success(request, "Bo'lim muvaffaqiyatli saqlandi!")
        return redirect('admin_sections')

    return render(request, 'custom_admin/section_form.html', {
        'item': item,
        'movies': movies,
        'section_choices': AnimeSectionItem.SECTION_CHOICES,
    })


@user_passes_test(is_admin, login_url='/')
def admin_section_delete(request, pk):
    item = get_object_or_404(AnimeSectionItem, pk=pk)
    item.delete()
    messages.success(request, "Bo'lim elementi o'chirildi!")
    return redirect('admin_sections')


# =======================
# NOTICE (E'lonlar)
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_notices(request):
    notices = Notice.objects.all().order_by('-created_at')
    push_subscribers_count = PushSubscription.objects.count()
    unique_push_users = PushSubscription.objects.values('user').distinct().count()
    total_users_count = CustomUser.objects.count()

    return render(request, 'custom_admin/list_base.html', {
        'page_title': "E'lonlar",
        'items': notices,
        'type': 'notice',
        'push_subscribers_count': push_subscribers_count,
        'unique_push_users': unique_push_users,
        'total_users_count': total_users_count,
    })


@user_passes_test(is_admin, login_url='/')
def admin_notice_form(request, pk=None):
    notice = get_object_or_404(Notice, pk=pk) if pk else None
    push_subscribers_count = PushSubscription.objects.count()
    unique_push_users = PushSubscription.objects.values('user').distinct().count()
    total_users_count = CustomUser.objects.count()

    if request.method == 'POST':
        is_new = notice is None
        if not notice:
            notice = Notice()
        notice.title = request.POST.get('title', '').strip()
        notice.message = request.POST.get('message', '').strip()
        notice.notice_type = 'admin'  # <-- doim 'admin', forma orqali o'zgartirilmaydi
        notice.target_user = None  # <-- hammaga ko'rinishi uchun bo'sh
        notice.created_by = request.user
        notice.is_active = request.POST.get('is_active') == 'on' or 'is_active' in request.POST
        notice.save()

        send_push = request.POST.get('send_push') == 'on' or 'send_push' in request.POST or is_new
        sent_count = 0
        if notice.is_active and send_push:
            try:
                from .views import send_broadcast_push_notification
                sent_count = send_broadcast_push_notification(
                    title=notice.title or "BESTMEDIA E'lon",
                    body=notice.message[:150],
                    url='/notice/'
                )
            except Exception as e:
                print("admin_notice_form push xatosi:", e)

        if sent_count > 0:
            messages.success(request,
                             f"E'lon muvaffaqiyatli saqlandi va {sent_count} ta foydalanuvchi qurilmasiga Push bildirishnoma yuborildi!")
        else:
            messages.success(request, "E'lon muvaffaqiyatli saqlandi!")
        return redirect('admin_notices')

    return render(request, 'custom_admin/notice_form.html', {
        'notice': notice,
        'push_subscribers_count': push_subscribers_count,
        'unique_push_users': unique_push_users,
        'total_users_count': total_users_count,
    })


@user_passes_test(is_admin, login_url='/')
def admin_notice_delete(request, pk):
    notice = get_object_or_404(Notice, pk=pk)
    notice.delete()
    messages.success(request, "E'lon o'chirildi!")
    return redirect('admin_notices')


# =======================
# ANIME HAQIDA (about_info)
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_animehaqida_form(request, movie_id):
    movie = get_object_or_404(Movie, pk=movie_id)

    if request.method == 'POST':
        movie.about_info = request.POST.get('about_info', '').strip()
        movie.save(update_fields=['about_info'])
        messages.success(request, "Anime haqida ma'lumot saqlandi!")
        return redirect('admin_movies')

    return render(request, 'custom_admin/animehaqida_form.html', {'movie': movie})


# =======================
# ANIME KADRLAR (frames)
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_kadrlar_form(request, movie_id):
    movie = get_object_or_404(Movie, pk=movie_id)
    frames = movie.frames.all().order_by('order', 'created_at')

    if request.method == 'POST':
        if frames.count() >= 5:
            messages.error(request, "Bitta anime uchun maksimal 5 ta kadr yuklash mumkin.")
            return redirect('admin_kadrlar_form', movie_id=movie.id)

        image = request.FILES.get('image')
        if not image:
            messages.error(request, "Rasm tanlanmadi!")
            return redirect('admin_kadrlar_form', movie_id=movie.id)

        try:
            order = int(request.POST.get('order', 0))
        except (TypeError, ValueError):
            order = 0

        MovieFrame.objects.create(movie=movie, image=image, order=order)
        messages.success(request, "Kadr muvaffaqiyatli qo'shildi!")
        return redirect('admin_kadrlar_form', movie_id=movie.id)

    return render(request, 'custom_admin/kadrlar_form.html', {
        'movie': movie,
        'frames': frames,
    })


@user_passes_test(is_admin, login_url='/')
def admin_kadrlar_delete(request, pk):
    frame = get_object_or_404(MovieFrame, pk=pk)
    movie_id = frame.movie_id
    frame.delete()
    messages.success(request, "Kadr o'chirildi!")
    return redirect('admin_kadrlar_form', movie_id=movie_id)


# =======================
# JACKPOT KODLAR (ADMIN)
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_jackpot_list(request):
    codes = JackpotCode.objects.all().order_by('-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Jackpot kodlar',
        'items': codes,
        'type': 'jackpot'
    })


@user_passes_test(is_admin, login_url='/')
def admin_jackpot_form(request, pk=None):
    jackpot = get_object_or_404(JackpotCode, pk=pk) if pk else None

    if request.method == 'POST':
        if not jackpot:
            jackpot = JackpotCode()

        jackpot.code = request.POST.get('code', '').strip()
        jackpot.reward_type = request.POST.get('reward_type', 'balance')

        def _to_int(name):
            try:
                return int(request.POST.get(name, 0) or 0)
            except (TypeError, ValueError):
                return 0

        jackpot.vip_hours = _to_int('vip_hours')
        jackpot.vip_days = _to_int('vip_days')
        jackpot.balance_amount = _to_int('balance_amount')
        jackpot.max_uses = _to_int('max_uses')

        expires_at = request.POST.get('expires_at', '').strip()
        if expires_at:
            from django.utils.dateparse import parse_datetime
            jackpot.expires_at = parse_datetime(expires_at)
        else:
            jackpot.expires_at = None

        jackpot.is_active = request.POST.get('is_active') == 'on'

        if not jackpot.created_by_id:
            jackpot.created_by = request.user

        try:
            jackpot.save()
        except Exception:
            messages.error(request, "Bu kod allaqachon mavjud yoki xatolik yuz berdi.")
            return render(request, 'custom_admin/jackpot_form.html', {
                'jackpot': jackpot,
                'reward_choices': JackpotCode.REWARD_CHOICES,
            })

        messages.success(request, "Jackpot kod muvaffaqiyatli saqlandi!")
        return redirect('admin_jackpot_form', pk=jackpot.pk)

    uses = jackpot.uses.select_related('user').order_by('-used_at') if jackpot else []

    return render(request, 'custom_admin/jackpot_form.html', {
        'jackpot': jackpot,
        'reward_choices': JackpotCode.REWARD_CHOICES,
        'uses': uses,
    })


@user_passes_test(is_admin, login_url='/')
def admin_jackpot_delete(request, pk):
    jackpot = get_object_or_404(JackpotCode, pk=pk)
    jackpot.delete()
    messages.success(request, "Jackpot kod o'chirildi!")
    return redirect('admin_jackpot_list')


@user_passes_test(is_admin, login_url='/')
def admin_jackpot_cancel_user(request, pk):
    """Bitta foydalanuvchining shu koddan foydalanishini ID orqali bekor qilish."""
    jackpot = get_object_or_404(JackpotCode, pk=pk)
    if request.method != 'POST':
        return redirect('admin_jackpot_form', pk=pk)

    user_id = request.POST.get('user_id', '').strip()
    if not user_id.isdigit():
        messages.error(request, "Foydalanuvchi ID noto'g'ri kiritildi.")
        return redirect('admin_jackpot_form', pk=jackpot.pk)

    use = JackpotCodeUse.objects.filter(code=jackpot, user_id=user_id).first()
    if use:
        use.delete()
        messages.success(request,
                         f"#{user_id} ID li foydalanuvchi uchun jackpot bekor qilindi. U kodni qayta ishlata oladi.")
    else:
        messages.error(request, f"#{user_id} ID li foydalanuvchi bu koddan foydalanmagan.")
    return redirect('admin_jackpot_form', pk=jackpot.pk)


# =======================
# HISOBIM BOSHQARUVI (BALANS)
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_hisob_list(request):
    balances = UserBalance.objects.select_related('user').order_by('-amount')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': "Foydalanuvchilar hisobi",
        'items': balances,
        'type': 'hisob'
    })


@user_passes_test(is_admin, login_url='/')
def admin_hisob_form(request, user_id=None):
    target_user = None
    balance = None
    history = []

    lookup_id = user_id or request.GET.get('user_id', '').strip()
    if lookup_id:
        target_user = CustomUser.objects.filter(id=lookup_id).first()
        if target_user:
            balance, _ = UserBalance.objects.get_or_create(user=target_user)
            history = AccountHistory.objects.filter(user=target_user).order_by('-created_at')[:30]
        else:
            messages.error(request, f"#{lookup_id} ID li foydalanuvchi topilmadi.")

    if request.method == 'POST':
        uid = request.POST.get('user_id', '').strip()
        action = request.POST.get('action')
        try:
            amount = int(request.POST.get('amount', 0))
        except (TypeError, ValueError):
            amount = 0

        target_user = CustomUser.objects.filter(id=uid).first()
        if not target_user:
            messages.error(request, f"#{uid} ID li foydalanuvchi topilmadi.")
            return redirect('admin_hisob_form_lookup')

        balance, _ = UserBalance.objects.get_or_create(user=target_user)

        if amount <= 0:
            messages.error(request, "To'g'ri summa kiriting.")
            return redirect('admin_hisob_form', user_id=target_user.id)

        if action == 'toldirish':
            UserBalance.objects.filter(user=target_user).update(amount=F('amount') + amount)
            AccountHistory.objects.create(
                user=target_user,
                text=f"Admin tomonidan hisobingiz {amount:,} so'm ga to'ldirildi".replace(',', '.')
            )
            messages.success(request, f"{target_user.username} hisobiga {amount:,} so'm qo'shildi.".replace(',', '.'))
        elif action == 'yechish':
            balance.refresh_from_db()
            if balance.amount < amount:
                messages.error(request, "Foydalanuvchi hisobida yetarli mablag' yo'q.")
                return redirect('admin_hisob_form', user_id=target_user.id)
            UserBalance.objects.filter(user=target_user).update(amount=F('amount') - amount)
            AccountHistory.objects.create(
                user=target_user,
                text=f"Admin tomonidan hisobingizdan {amount:,} so'm yechib olindi".replace(',', '.')
            )
            messages.success(request, f"{target_user.username} hisobidan {amount:,} so'm yechildi.".replace(',', '.'))
        else:
            messages.error(request, "Noto'g'ri amal.")

        return redirect('admin_hisob_form', user_id=target_user.id)

    return render(request, 'custom_admin/hisob_form.html', {
        'target_user': target_user,
        'balance': balance,
        'history': history,
    })


# =======================
# QARZ SO'ROVLARI (ADMIN)
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_qarz_list(request):
    debts = DebtRequest.objects.select_related('user').order_by('-created_at')
    return render(request, 'custom_admin/qarz_tastiq_form.html', {
        'page_title': "Qarz so'rovlari",
        'debts': debts,
    })


@user_passes_test(is_admin, login_url='/')
def admin_qarz_tasdiqlash(request, pk):
    debt = get_object_or_404(DebtRequest, pk=pk)
    if debt.status != 'pending':
        messages.error(request, "Bu so'rov allaqachon ko'rib chiqilgan.")
        return redirect('admin_qarz_list')

    UserBalance.objects.get_or_create(user=debt.user)
    UserBalance.objects.filter(user=debt.user).update(amount=F('amount') + debt.amount)
    debt.status = 'approved'
    debt.processed_at = tz_utils.now()
    debt.save()
    AccountHistory.objects.create(
        user=debt.user,
        text=f"{debt.amount:,} so'm qarz so'rovi tasdiqlandi, hisobingizga qo'shildi".replace(',', '.')
    )
    messages.success(request, f"{debt.user.username} uchun qarz so'rovi tasdiqlandi.")
    return redirect('admin_qarz_list')


@user_passes_test(is_admin, login_url='/')
def admin_qarz_rad(request, pk):
    debt = get_object_or_404(DebtRequest, pk=pk)
    if debt.status != 'pending':
        messages.error(request, "Bu so'rov allaqachon ko'rib chiqilgan.")
        return redirect('admin_qarz_list')

    debt.status = 'rejected'
    debt.processed_at = tz_utils.now()
    debt.save()
    AccountHistory.objects.create(
        user=debt.user,
        text=f"{debt.amount:,} so'm qarz so'rovi rad etildi".replace(',', '.')
    )
    messages.success(request, f"{debt.user.username} uchun qarz so'rovi rad etildi.")
    return redirect('admin_qarz_list')


# =======================
# REELBEST (ADMIN)
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_reelbest_list(request):
    reels = ReelBest.objects.select_related('user', 'movie').order_by('-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'ReelBest',
        'items': reels,
        'type': 'reelbest'
    })


@user_passes_test(is_admin, login_url='/')
def admin_reelbest_form(request, pk=None):
    reel = get_object_or_404(ReelBest, pk=pk) if pk else None
    movies = Movie.objects.all().order_by('title')

    if request.method == 'POST':
        if not reel:
            reel = ReelBest()

        reel.title = request.POST.get('title', '').strip() or None
        reel.description = request.POST.get('description', '').strip() or None

        movie_id = request.POST.get('movie')
        reel.movie = Movie.objects.get(id=movie_id) if movie_id else None

        video_url = request.POST.get('video_url', '').strip()
        reel.video_url = video_url or None

        if not reel.user_id:
            reel.user = request.user

        video_file = request.FILES.get('video_file')
        thumbnail = request.FILES.get('thumbnail')
        if video_file:
            reel.video_file = video_file
        if thumbnail:
            reel.thumbnail = thumbnail

        try:
            reel.save()
        except Exception:
            err_msg = "Video yuklanmadi. Video URL kiriting yoki to'g'ri video formatini yuklang."
            if _is_ajax(request):
                return JsonResponse({'ok': False, 'error': err_msg}, status=400)
            messages.error(request, err_msg)
            return render(request, 'custom_admin/reelbest_form.html', {'reel': reel, 'movies': movies})

        if _is_ajax(request):
            return JsonResponse({'ok': True, 'redirect_url': reverse('admin_reelbest_list')})

        messages.success(request, "ReelBest muvaffaqiyatli saqlandi!")
        return redirect('admin_reelbest_list')

    return render(request, 'custom_admin/reelbest_form.html', {'reel': reel, 'movies': movies})


@user_passes_test(is_admin, login_url='/')
def admin_reelbest_delete(request, pk):
    reel = get_object_or_404(ReelBest, pk=pk)
    reel.delete()
    messages.success(request, "ReelBest o'chirildi!")
    return redirect('admin_reelbest_list')


# =======================
# PREMIUM AZOLAR (VIP RO'YXATI)
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_premium_list(request):
    vip_users = VipUser.objects.filter(is_vip=True).select_related('user').order_by('-vip_expire')
    total_vip = vip_users.count()
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Premium azolar',
        'items': vip_users,
        'type': 'premium',
        'total_vip': total_vip,
    })


@user_passes_test(is_admin, login_url='/')
def admin_premium_form(request, pk):
    vip = get_object_or_404(VipUser, pk=pk)

    if request.method == 'POST':
        vip.tier = request.POST.get('tier', vip.tier)
        vip.is_vip = request.POST.get('is_vip') == 'on'

        expires_at = request.POST.get('vip_expire', '').strip()
        if expires_at:
            from django.utils.dateparse import parse_datetime
            vip.vip_expire = parse_datetime(expires_at)
        else:
            vip.vip_expire = None

        vip.save()
        messages.success(request, f"{vip.user.username} uchun obuna ma'lumotlari yangilandi!")
        return redirect('admin_premium_list')

    return render(request, 'custom_admin/premium_form.html', {'vip': vip})


@user_passes_test(is_admin, login_url='/')
def admin_premium_cancel(request, pk):
    vip = get_object_or_404(VipUser, pk=pk)
    vip.is_vip = False
    vip.tier = 'basic'
    vip.vip_expire = None
    vip.save()
    messages.success(request, f"{vip.user.username} obunasi bekor qilindi!")
    return redirect('admin_premium_list')


# =======================
# SO'ROVNOMALAR (POLL)
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_polls(request):
    polls = Poll.objects.all().order_by('-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': "So'rovnomalar",
        'items': polls,
        'type': 'poll'
    })


@user_passes_test(is_admin, login_url='/')
def admin_poll_form(request, pk=None):
    poll = get_object_or_404(Poll, pk=pk) if pk else None
    options = poll.options.all().order_by('order', 'id') if poll else []

    if request.method == 'POST':
        if not poll:
            poll = Poll()

        poll.question = request.POST.get('question', '').strip()
        poll.subtitle = request.POST.get('subtitle', '').strip() or "So'rovnoma"
        poll.multiple_choice = request.POST.get('multiple_choice') == 'on'
        poll.vip_only = request.POST.get('vip_only') == 'on'
        poll.is_active = request.POST.get('is_active') == 'on'
        if not poll.created_by_id:
            poll.created_by = request.user

        if not poll.question:
            messages.error(request, "Savol matni bo'sh bo'lmasin.")
            return render(request, 'custom_admin/statistika_form.html', {'poll': poll, 'options': options})

        poll.save()

        # ================= VARIANTLARNI SAQLASH =================
        option_ids = request.POST.getlist('option_id[]')
        option_texts = request.POST.getlist('option_text[]')

        kept_ids = []
        order = 0
        for i, text in enumerate(option_texts):
            text = text.strip()
            if not text:
                continue
            opt_id = option_ids[i] if i < len(option_ids) else ''
            if opt_id and opt_id.isdigit():
                PollOption.objects.filter(id=opt_id, poll=poll).update(text=text, order=order)
                kept_ids.append(int(opt_id))
            else:
                new_opt = PollOption.objects.create(poll=poll, text=text, order=order)
                kept_ids.append(new_opt.id)
            order += 1

        # ro'yxatda bo'lmay qolgan eski variantlarni o'chirish
        PollOption.objects.filter(poll=poll).exclude(id__in=kept_ids).delete()

        if PollOption.objects.filter(poll=poll).count() < 2:
            messages.warning(request, "Diqqat: so'rovnomada kamida 2 ta variant bo'lishi tavsiya etiladi.")

        messages.success(request, "So'rovnoma muvaffaqiyatli saqlandi!")
        return redirect('admin_polls')

    return render(request, 'custom_admin/statistika_form.html', {'poll': poll, 'options': options})


@user_passes_test(is_admin, login_url='/')
def admin_poll_delete(request, pk):
    poll = get_object_or_404(Poll, pk=pk)
    poll.delete()
    messages.success(request, "So'rovnoma o'chirildi!")
    return redirect('admin_polls')


# =======================
# VIP TASHAKKUR VIDEOLARI
# =======================
@user_passes_test(is_admin, login_url='/')
def admin_vip_videos(request):
    videos = VipThankVideo.objects.all().order_by('-created_at')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'VIP Box Videolari',
        'items': videos,
        'type': 'vip_video',
    })


@user_passes_test(is_admin, login_url='/')
def admin_vip_video_form(request, pk=None):
    video_obj = get_object_or_404(VipThankVideo, pk=pk) if pk else None
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        is_active = request.POST.get('is_active') == 'on'
        video_file = request.FILES.get('video')

        if not video_obj and not video_file:
            messages.error(request, "Video faylini yuklash shart!")
            return render(request, 'custom_admin/vip_video_form.html', {'video_obj': video_obj})

        if video_obj:
            video_obj.title = title
            video_obj.is_active = is_active
            if video_file:
                video_obj.video = video_file
            video_obj.save()
            messages.success(request, "VIP video muvaffaqiyatli yangilandi!")
        else:
            VipThankVideo.objects.create(
                title=title,
                video=video_file,
                is_active=is_active
            )
            messages.success(request, "Yangi VIP video muvaffaqiyatli qo'shildi!")
        return redirect('admin_vip_videos')

    return render(request, 'custom_admin/vip_video_form.html', {'video_obj': video_obj})


@user_passes_test(is_admin, login_url='/')
def admin_vip_video_delete(request, pk):
    video_obj = get_object_or_404(VipThankVideo, pk=pk)
    video_obj.delete()
    messages.success(request, "VIP video o'chirildi!")
    return redirect('admin_vip_videos')

# =======================
# ADMINLAR (FAQAT ASOSIY ADMIN, ID=1)
# =======================
@user_passes_test(is_main_admin, login_url='/')
def admin_admins(request):
    admins = CustomUser.objects.filter(
        Q(is_superuser=True) | Q(is_staff=True) | Q(is_admin_user=True)
    ).order_by('id')
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Adminlar',
        'items': admins,
        'type': 'admin',
        'total_admins': admins.count(),
    })


@user_passes_test(is_main_admin, login_url='/')
def admin_admin_lookup(request):
    """ID orqali foydalanuvchini topib, admin formasiga o'tkazadi"""
    uid = request.GET.get('user_id', '').strip()
    if uid.isdigit() and CustomUser.objects.filter(id=uid).exists():
        return redirect('admin_admin_form', pk=int(uid))
    messages.error(request, f"#{uid} ID li foydalanuvchi topilmadi.")
    return redirect('admin_admins')


@user_passes_test(is_main_admin, login_url='/')
def admin_admin_form(request, pk):
    target = get_object_or_404(CustomUser, pk=pk)

    if target.id == 1:
        messages.error(request, "Asosiy admin vakolatlarini o'zgartirib bo'lmaydi.")
        return redirect('admin_admins')

    if request.method == 'POST':
        is_superuser = request.POST.get('is_superuser') == 'on'
        is_staff = request.POST.get('is_staff') == 'on'
        is_admin_user = request.POST.get('is_admin_user') == 'on'

        if is_superuser:
            is_staff = True
            is_admin_user = True

        target.is_superuser = is_superuser
        target.is_staff = is_staff
        target.is_admin_user = is_admin_user
        target.is_active = request.POST.get('is_active') == 'on'
        target.save(update_fields=['is_superuser', 'is_staff', 'is_admin_user', 'is_active'])

        messages.success(request, f"{target.username} vakolatlari yangilandi!")
        return redirect('admin_admins')

    return render(request, 'custom_admin/admin_best_form.html', {'target': target})


@user_passes_test(is_main_admin, login_url='/')
def admin_admin_remove(request, pk):
    if request.method != 'POST':
        return redirect('admin_admins')

    target = get_object_or_404(CustomUser, pk=pk)
    if target.id == 1:
        messages.error(request, "Asosiy adminni olib bo'lmaydi.")
        return redirect('admin_admins')

    target.is_superuser = False
    target.is_staff = False
    target.is_admin_user = False
    target.save(update_fields=['is_superuser', 'is_staff', 'is_admin_user'])
    messages.success(request, f"{target.username} adminlikdan olindi.")
    return redirect('admin_admins')

# =======================
# ADMIN VAKOLATLARI (FAQAT ASOSIY ADMIN)
# =======================
@user_passes_test(is_main_admin, login_url='/')
def admin_admin_perms(request, pk):
    target = get_object_or_404(CustomUser, pk=pk)

    if target.id == 1:
        messages.error(request, "Asosiy admin vakolatlarini o'zgartirib bo'lmaydi.")
        return redirect('admin_admins')

    profile, _ = AdminProfile.objects.get_or_create(user=target)

    if request.method == 'POST':
        profile.all_access = request.POST.get('all_access') == 'on'
        selected = [k for k in request.POST.getlist('sections') if k in SECTION_KEYS]
        profile.allowed_sections = ','.join(selected)
        profile.save()
        messages.success(request, f"{target.username} uchun bo'limlar yangilandi!")
        return redirect('admin_admin_perms', pk=target.id)

    selected = profile.sections_list()
    section_rows = [
        {'key': k, 'label': label, 'checked': k in selected}
        for k, label in SECTIONS
    ]
    logs = AdminActionLog.objects.filter(user=target)[:100]

    return render(request, 'custom_admin/admin_perms_form.html', {
        'target': target,
        'profile': profile,
        'section_rows': section_rows,
        'logs': logs,
        'logs_total': AdminActionLog.objects.filter(user=target).count(),
    })

# =======================
# DARAJA (BST) BOSHQARUVI
# =======================
def _bst_stage(level):
    idx = 0 if level <= 10 else min((level - 1) // 10, 5)
    _, name, color = BST_STAGES[idx]
    return name, color


@user_passes_test(is_admin, login_url='/')
def admin_daraja_list(request):
    items = list(
        daraja_kutarish.objects.select_related('user').order_by('-level', '-updated_at')
    )
    for it in items:
        it.stage_name, it.stage_color = _bst_stage(it.level)

    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Daraja (BST)',
        'items': items,
        'type': 'daraja',
        'total_daraja': sum(1 for it in items if it.level > 0),
        'bst_max': BST_MAX,
        'goal': BST_PREMIUM_GOAL,
    })


@user_passes_test(is_admin, login_url='/')
def admin_daraja_form(request, user_id=None):
    # ---------- POST: amallar ----------
    if request.method == 'POST':
        uid = request.POST.get('user_id', '').strip()
        action = request.POST.get('action')

        target_user = CustomUser.objects.filter(id=uid).first() if uid.isdigit() else None
        if not target_user:
            messages.error(request, f"#{uid} ID li foydalanuvchi topilmadi.")
            return redirect('admin_daraja_form_lookup')

        try:
            amount = int(request.POST.get('amount', 0) or 0)
        except (TypeError, ValueError):
            amount = 0

        with transaction.atomic():
            data, _ = daraja_kutarish.objects.select_for_update().get_or_create(user=target_user)

            if action == 'set':
                try:
                    lvl = int(request.POST.get('level', 0))
                except (TypeError, ValueError):
                    messages.error(request, "To'g'ri qiymat kiriting.")
                    return redirect('admin_daraja_form', user_id=target_user.id)
                data.level = max(0, min(lvl, BST_MAX))
                data.save()
                messages.success(request, f"{target_user.username} darajasi {data.level} BST ga o'rnatildi.")

            elif action in ('add', 'sub'):
                if amount <= 0:
                    messages.error(request, "To'g'ri miqdor kiriting.")
                    return redirect('admin_daraja_form', user_id=target_user.id)
                if action == 'add':
                    data.level = min(data.level + amount, BST_MAX)
                    messages.success(request, f"{target_user.username} ga BST qo'shildi. Hozir: {data.level}")
                else:
                    data.level = max(data.level - amount, 0)
                    messages.success(request, f"{target_user.username} dan BST ayirildi. Hozir: {data.level}")
                data.save()

            elif action == 'toggle_reward':
                data.reward_claimed = not data.reward_claimed
                data.save()
                holat = "olingan" if data.reward_claimed else "olinmagan"
                messages.success(request, f"Yutuq holati: {holat}.")

            elif action == 'puzzle_reset':
                data.puzzle_last_done = None
                data.puzzle_cells = ''
                data.puzzle_started_at = None
                data.save()
                messages.success(request, f"{target_user.username} uchun puzzle limiti bekor qilindi.")

            elif action == 'reset':
                data.level = 0
                data.reward_claimed = False
                data.puzzle_last_done = None
                data.puzzle_cells = ''
                data.puzzle_started_at = None
                data.save()
                BstLog.objects.filter(user=target_user).delete()
                messages.success(request, f"{target_user.username} darajasi to'liq 0 ga tushirildi.")

            else:
                messages.error(request, "Noto'g'ri amal.")

        return redirect('admin_daraja_form', user_id=target_user.id)

    # ---------- GET: ko'rsatish ----------
    target_user = None
    lookup_id = user_id or request.GET.get('user_id', '').strip()
    if lookup_id:
        target_user = CustomUser.objects.filter(id=lookup_id).first() if str(lookup_id).isdigit() else None
        if not target_user:
            messages.error(request, f"#{lookup_id} ID li foydalanuvchi topilmadi.")

    ctx = {'target_user': None}
    if target_user:
        data, _ = daraja_kutarish.objects.get_or_create(user=target_user)
        bst = min(data.level, BST_MAX)
        stage_name, stage_color = _bst_stage(bst)
        ctx = {
            'target_user': target_user,
            'data': data,
            'stage_name': stage_name,
            'stage_color': stage_color,
            'bst_max': BST_MAX,
            'goal': BST_PREMIUM_GOAL,
            'goal_left': max(BST_PREMIUM_GOAL - bst, 0),
            'percent_css': f"{bst / BST_MAX * 100:.2f}",
            'puzzle_in_progress': bool(data.puzzle_cells and data.puzzle_started_at),
            'logs': BstLog.objects.filter(user=target_user).order_by('-created_at')[:30],
        }

    return render(request, 'custom_admin/darajabst_form.html', ctx)




def _pv_set_status(ver, status, note=''):
    changed = ver.status != status
    ver.status = status
    ver.admin_note = note[:255] if status == 'rejected' else ''
    ver.processed_at = None if status == 'pending' else tz_utils.now()
    if changed:
        ver.seen_by_user = False   # foydalanuvchi natija xabarini qayta ko'radi
    ver.save()


@user_passes_test(is_admin, login_url='/')
def admin_profverify_list(request):
    items = (
        ProfileVerification.objects.select_related('user')
        .annotate(_o=Case(
            When(status='pending', then=Value(0)),
            When(status='approved', then=Value(1)),
            default=Value(2), output_field=IntegerField()))
        .order_by('_o', '-requested_at')
    )
    return render(request, 'custom_admin/list_base.html', {
        'page_title': 'Profil tasdiqlash',
        'items': items,
        'type': 'profverify',
        'pending_count': ProfileVerification.objects.filter(status='pending').count(),
        'approved_count': ProfileVerification.objects.filter(status='approved').count(),
    })


@user_passes_test(is_admin, login_url='/')
def admin_profverify_lookup(request):
    """ID orqali foydalanuvchini topib, tasdiqlash formasini ochadi (yozuv yo'q bo'lsa yaratadi)"""
    uid = request.GET.get('user_id', '').strip()
    target = CustomUser.objects.filter(id=uid).first() if uid.isdigit() else None
    if not target:
        messages.error(request, f"#{uid} ID li foydalanuvchi topilmadi.")
        return redirect('admin_profverify_list')
    ver, _ = ProfileVerification.objects.get_or_create(user=target, defaults={'status': 'pending'})
    return redirect('admin_profverify_form', pk=ver.pk)


@user_passes_test(is_admin, login_url='/')
def admin_profverify_action(request, pk, action):
    """Ro'yxatdan tezkor: approve / reject / pending"""
    if request.method != 'POST':
        return redirect('admin_profverify_list')
    ver = get_object_or_404(ProfileVerification, pk=pk)
    if action == 'approve':
        _pv_set_status(ver, 'approved')
        messages.success(request, f"{ver.user.username} akkaunti tasdiqlandi.")
    elif action == 'reject':
        _pv_set_status(ver, 'rejected', request.POST.get('admin_note', '').strip())
        messages.error(request, f"{ver.user.username} so'rovi rad etildi.")
    elif action == 'pending':
        _pv_set_status(ver, 'pending')
        messages.success(request, f"{ver.user.username} so'rovi kutilmoqdaga qaytarildi.")
    return redirect('admin_profverify_list')

@user_passes_test(is_admin, login_url='/')
def admin_profverify_form(request, pk):
    ver = get_object_or_404(ProfileVerification.objects.select_related('user'), pk=pk)
    target = ver.user

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'save_status':
            status = request.POST.get('status')
            if status in dict(ProfileVerification.STATUS_CHOICES):
                _pv_set_status(ver, status, request.POST.get('admin_note', '').strip())
                messages.success(request, "Holat saqlandi.")
            else:
                messages.error(request, "Noto'g'ri holat.")

        elif action == 'save_info':
            info, _ = PublicProfileInfo.objects.get_or_create(user=target)
            info.ifo = request.POST.get('ifo', '').strip()[:120]
            info.nickname = request.POST.get('nickname', '').strip()[:80]
            info.fandub = request.POST.get('fandub', '').strip()[:150]
            info.status_text = request.POST.get('status_text', '').strip()[:150]
            info.motto = request.POST.get('motto', '').strip()[:200]
            info.save()
            messages.success(request, "Ma'lumotlar saqlandi.")

        elif action == 'clear_bg':
            info = PublicProfileInfo.objects.filter(user=target).first()
            if info:
                info.bg_color = None
                info.bg_image_url = ''
                info.bg_source_url = ''
                info.save()
            messages.success(request, "Profil foni tozalandi.")

        elif action == 'delete_card':
            ProfileCard.objects.filter(pk=request.POST.get('card_id'), user=target).delete()
            messages.success(request, "Card o'chirildi.")

        elif action == 'delete_role':
            ProfileRole.objects.filter(pk=request.POST.get('role_id'), card__user=target).delete()
            messages.success(request, "Rol o'chirildi.")

        # ===== YANGI: admin foydalanuvchi nomidan fon / card / rol qo'shadi =====
        elif action in ('set_bg_image', 'set_bg_color', 'add_card', 'add_role'):

            # faqat tasdiqlangan akkauntga (ochiq profil faqat shunda ko'rinadi)
            if ver.status != 'approved':
                messages.error(request, "Avval akkauntni «Tasdiqlangan» holatiga o'tkazing.")

            # --- fon: Pinterest rasm ---
            elif action == 'set_bg_image':
                url = request.POST.get('url', '').strip()
                img = _resolve_pin_image(url)
                if not img:
                    messages.error(request, "Pinterest havolasidan rasm olinmadi. Havolani tekshiring.")
                else:
                    info, _ = PublicProfileInfo.objects.get_or_create(user=target)
                    info.bg_color = None            # rasm qo'ysak, rang o'chadi
                    info.bg_image_url = img
                    info.bg_source_url = url
                    info.save()
                    messages.success(request, "Fon rasmi o'rnatildi.")

            # --- fon: tayyor rang ---
            elif action == 'set_bg_color':
                color = ProfileBgColor.objects.filter(pk=request.POST.get('color_id')).first()
                if not color:
                    messages.error(request, "Rang topilmadi.")
                else:
                    info, _ = PublicProfileInfo.objects.get_or_create(user=target)
                    info.bg_color = color
                    info.bg_image_url = ''          # rang qo'ysak, rasm o'chadi
                    info.bg_source_url = ''
                    info.save()
                    messages.success(request, f"Fon rangi «{color.name}» o'rnatildi.")

            # --- yangi card ---
            elif action == 'add_card':
                title = request.POST.get('title', '').strip()[:100]
                url = request.POST.get('url', '').strip()
                if not title or not url:
                    messages.error(request, "Card nomi va Pinterest havolasini kiriting.")
                else:
                    img = _resolve_pin_image(url)
                    if not img:
                        messages.error(request, "Pinterest havolasidan rasm olinmadi.")
                    else:
                        card = ProfileCard(user=target, title=title, image_url=img)
                        _set_if_field(card, 'source_url', url)
                        card.save()
                        messages.success(request, f"«{title}» card qo'shildi.")

            # --- yangi rol (card ichiga) ---
            elif action == 'add_role':
                card = ProfileCard.objects.filter(pk=request.POST.get('card_id'), user=target).first()
                name = request.POST.get('name', '').strip()[:100]
                url = request.POST.get('url', '').strip()
                if not card:
                    messages.error(request, "Card topilmadi.")
                elif not name or not url:
                    messages.error(request, "Rol nomi va Pinterest havolasini kiriting.")
                else:
                    img = _resolve_pin_image(url)
                    if not img:
                        messages.error(request, "Pinterest havolasidan rasm olinmadi.")
                    else:
                        role = ProfileRole(card=card, name=name, image_url=img)
                        _set_if_field(role, 'source_url', url)
                        role.save()
                        messages.success(request, f"«{name}» roli qo'shildi.")

        return redirect('admin_profverify_form', pk=ver.pk)

    return render(request, 'custom_admin/profiltastiq_form.html', {
        'ver': ver,
        'target': target,
        'info': PublicProfileInfo.objects.select_related('bg_color').filter(user=target).first(),
        'cards': target.pp_cards.prefetch_related('roles'),
        'status_choices': ProfileVerification.STATUS_CHOICES,
        'bg_colors': ProfileBgColor.objects.all(),     # YANGI: rang tanlash uchun
    })


def _pin_host_ok(url):
    """Faqat Pinterest havolalariga ruxsat beramiz."""
    try:
        p = urlparse(url)
    except Exception:
        return False
    if p.scheme not in ('http', 'https'):
        return False
    host = (p.hostname or '').lower()
    return any(host == h or host.endswith('.' + h) for h in _PIN_HOSTS)


def _resolve_pin_image(url):
    """Pinterest havoladan rasm manzilini qaytaradi (topilmasa None)."""
    url = (url or '').strip()
    if not _pin_host_ok(url):
        return None
    # to'g'ridan-to'g'ri rasm havolasi bo'lsa — o'zini qaytaramiz
    if (urlparse(url).hostname or '').lower().endswith('pinimg.com'):
        return url
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as r:
            if not _pin_host_ok(r.geturl()):
                return None
            body = r.read(600000).decode('utf-8', 'ignore')
    except Exception:
        return None
    m = (re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', body)
         or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', body))
    return html_lib.unescape(m.group(1)) if m else None


def _set_if_field(obj, name, value):
    """Modelda shunday maydon bo'lsagina qiymat beradi (xato chiqmasligi uchun)."""
    if name in [f.name for f in obj._meta.get_fields()]:
        setattr(obj, name, value)
