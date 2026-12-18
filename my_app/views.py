from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib import messages
from django.http import JsonResponse
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.utils.timezone import localtime
from datetime import timedelta
from zoneinfo import ZoneInfo
from django.db.models import Max
from django.core.paginator import Paginator
from django.utils import timezone
from django.db.models import F
from django.db import models
from django.db.models import Q
from django.urls import reverse
import re
from django.contrib.sessions.models import Session
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.core.paginator import Paginator
from django.template.loader import render_to_string
import json
from pywebpush import webpush, WebPushException
from django.conf import settings
import random
from django.db import transaction
from django.http import Http404
from django.contrib.auth import update_session_auth_hash
import requests
from urllib.parse import urlparse, urljoin
from django.utils.http import url_has_allowed_host_and_scheme


from .models import *

User = get_user_model()
NEWS_PAGE_SIZE = 9
BETA_HOME_TRIAL_DAYS = 7


PIN_DOMAINS = ('pin.it', 'pinterest.com', 'pinimg.com')
PIN_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/124.0 Safari/537.36')



# ================= PREMIUM PROFIL DIZAYN =================
PROFILE_BG_IMAGES = {
    'auto': [
        "https://i.pinimg.com/736x/c6/5b/e9/c65be95c075b8320206dede275efb86e.jpg",
        "https://i.pinimg.com/1200x/18/c8/d8/18c8d809a6254f49a777c265aeea96b9.jpg",
        "https://i.pinimg.com/1200x/6b/80/00/6b8000750955adf16beb24c7b8f7c843.jpg",
        "https://i.pinimg.com/1200x/83/f8/62/83f862f7c78bdc091ba731b363f9503c.jpg",
        "https://i.pinimg.com/736x/b8/3a/71/b83a71cd0b99803ae99b8945cf4f9d6f.jpg",
        "https://i.pinimg.com/736x/b9/54/b0/b954b0ad404755b289a3b651279d80a2.jpg",
    ],
    'boy': [
        "https://i.pinimg.com/736x/37/9e/dc/379edc1ff046f02d6ab88b30e31db40d.jpg",
        "https://i.pinimg.com/736x/28/4d/36/284d36687bdbf6d5efe729a85c003b72.jpg",
        "https://i.pinimg.com/736x/b9/6a/28/b96a281ce3b6b5dee37cbf5f8c0dbdc7.jpg",
        "https://i.pinimg.com/736x/55/06/dc/5506dc46d13fc5c45a34c054892905e0.jpg",
    ],
    'girl': [
        "https://i.pinimg.com/736x/4b/72/34/4b72347326af08813372779bec75bb49.jpg",
        "https://i.pinimg.com/736x/a1/0e/92/a10e92e1d8fcce89004172f7caf35ef5.jpg",
        "https://i.pinimg.com/736x/5d/2a/8b/5d2a8b45918a3fde015813c08da06021.jpg",
        "https://i.pinimg.com/736x/4b/64/98/4b64981e9f96ac9d4d944202a54193f2.jpg",
    ],
}
PROFILE_BG_LABELS = [('auto', 'Avto'), ('boy', "O'g'il bolalar"), ('girl', 'Qiz bolalar')]

PROFILE_MENU_IMAGES = [
    "https://i.pinimg.com/1200x/a1/ea/37/a1ea37ff55116bcdf478404177bb249a.jpg",
    "https://i.pinimg.com/1200x/ff/92/35/ff9235cd827885e439aef1bb9e153754.jpg",
    "https://i.pinimg.com/1200x/2b/69/4d/2b694d81a69d6cd52ddcec3d3a6e0fab.jpg",
    "https://i.pinimg.com/1200x/ad/5f/72/ad5f72869bd3b37c7862f1a572682ea2.jpg",
    "https://i.pinimg.com/1200x/b5/c7/0f/b5c70fe9470ec5bdc7e3c79888168aa6.jpg",
    "https://i.pinimg.com/1200x/da/66/ec/da66ecd52ccf2d2f4279c6e50fc0cce4.jpg",
    "https://i.pinimg.com/1200x/f1/d0/11/f1d0113e19c6bbfda196d4e54256b864.jpg",
    "",
]


def _is_premium_user(user):
    vip_data, _ = VipUser.objects.get_or_create(user=user)
    return vip_data.get_tier() in ['premium', 'vip'] or user.is_staff or user.is_admin_user

# =======================
# DARAJA OSHIRISH (BST)
# =======================
PUZZLE_IMAGE_URL = "https://i.pinimg.com/736x/21/6f/47/216f4718f7675003001a16e35585975e.jpg"
PUZZLE_REWARD_BST = 2
PUZZLE_MIN_SECONDS = 6      # bundan tez yechilsa rad etiladi

BST_STAGES = [
    ("0–10",  "Xira tilla",   "#8f8156"),
    ("11–20", "Tilla",        "#c9a93f"),
    ("21–30", "Yorqin tilla", "#ffc107"),
    ("31–40", "Zarhal",       "#ff9800"),
    ("41–50", "Olov",         "#ff5a36"),
    ("51–55", "Afsonaviy",    "#b45cff"),
]
BST_BOUNDS = [0, 10, 20, 30, 40, 50, 55]


def _tz_today():
    return localtime(timezone.now(), ZoneInfo('Asia/Tashkent')).strftime('%Y-%m-%d')


def _safe_url(names, fallback):
    for n in names:
        try:
            return reverse(n)
        except Exception:
            continue
    return fallback


def award_bst(user, source, ref, amount=1):
    """BST berish. Qancha qo'shilganini qaytaradi (0 = allaqachon berilgan yoki limit)."""
    if not getattr(user, 'is_authenticated', False):
        return 0
    try:
        with transaction.atomic():
            data, _ = daraja_kutarish.objects.select_for_update().get_or_create(user=user)
            if data.level >= BST_MAX:
                return 0
            if BstLog.objects.filter(user=user, source=source, ref=str(ref)).exists():
                return 0
            add = min(amount, BST_MAX - data.level)
            BstLog.objects.create(user=user, source=source, ref=str(ref), amount=add)
            data.level += add
            data.save()
            return add
    except Exception as e:
        print("BST xatosi:", e)   # asosiy amal (like/izoh) buzilmasin
        return 0


def _puzzle_next_time(data):
    if data.puzzle_last_done:
        nxt = data.puzzle_last_done + timedelta(hours=24)
        if nxt > timezone.now():
            return nxt
    return None



# =======================
# REGISTER
# =======================
def register(request):
    site_settings = SiteSettings.objects.last()
    context = {'site_settings': site_settings}

    if request.method == "POST":
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')

        if not username or not password:
            messages.error(request, "Username va parolni kiriting")
            return redirect('register')

        if CustomUser.objects.filter(username=username).exists():
            messages.error(request, "Bu username allaqachon ishlatilgan")
            return redirect('register')

        if email and CustomUser.objects.filter(email=email).exists():
            messages.error(request, "Bu email allaqachon ishlatilgan")
            return redirect('register')

        user = CustomUser(username=username, email=email)
        user.set_password(password)
        user.save()

        auth_login(request, user)
        messages.success(request, "Akaunt yaratildi")
        return redirect('home')

    return render(request, 'register.html', context)


# =======================
# LOGIN
# =======================
def login(request):
    site_settings = SiteSettings.objects.last()
    context = {'site_settings': site_settings}

    if request.method == "POST":
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        user = authenticate(request, username=username, password=password)
        if user:
            auth_login(request, user)
            request.session['mp3_played'] = False
            request.session['show_welcome'] = True

            # 1) qaytish manzilini o'qiymiz
            next_url = request.POST.get('next') or request.GET.get('next')

            # 2) manzil bor va o'z saytimizniki bo'lsa, o'sha yerga yuboramiz
            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)

            # 3) aks holda bosh sahifaga
            return redirect('home')
        else:
            messages.error(request, "Login yoki parol noto‘g‘ri")
            # xato parolda ham ?next= yo'qolmasin
            return redirect(request.get_full_path())

    return render(request, 'login.html', context)

# =======================
# LOGOUT
# =======================
def logout_view(request):
    auth_logout(request)
    return redirect('login')


# =======================
# HOME
# =======================
# =======================
# HOME
# =======================
def home(request):
    template_name = 'home.html'

    movies = Movie.objects.prefetch_related('episodes').annotate(
        last_episode=Max('episodes__created_at')
    ).order_by('-last_episode')

    hero_movies = list(
        Movie.objects.select_related('category').prefetch_related('episodes')
        .filter(is_home_featured=True)
        .order_by('home_featured_order', '-created_at')[:7]
    )

    recommended_movies = list(
        Movie.objects.select_related('category').prefetch_related('episodes')
        .order_by('-views_count', '-created_at')[:10]
    )

    categories = Category.objects.all()

    # ================= STORY =================
    stories = Story.objects.filter(
        is_active=True
    ).filter(
        models.Q(expires_at__gt=timezone.now()) | models.Q(expires_at__isnull=True)
    ).order_by('-created_at')

    seen_stories = set()
    if request.user.is_authenticated:
        seen_stories = set(
            StoryView.objects.filter(user=request.user)
            .values_list('story_id', flat=True)
        )

    # ================= KUNLIK / BARCHA ANIMELAR (endi HAR DOIM hisoblanadi) =================
    daily_movies = list(
        Movie.objects.select_related('category').prefetch_related('episodes')
        .filter(section_items__section='daily')
        .annotate(last_episode_at=Max('episodes__created_at'))
        .order_by(
            'section_items__order',
            F('last_episode_at').desc(nulls_last=True),
            '-created_at',
        )
    )

    all_movies_beta = list(
        Movie.objects.select_related('category').prefetch_related('episodes')
        .annotate(last_episode_at=Max('episodes__created_at'))
        .order_by(
            F('last_episode_at').desc(nulls_last=True),
            '-created_at',
        )[:20]
    )

    # ================= MP3 =================
    mp3_to_play = None
    fav_ids = []

    # ================= WELCOME TOAST =================
    show_welcome = False

    if request.user.is_authenticated:
        from .models import FavoriteAnime

        fav_ids = list(
            FavoriteAnime.objects.filter(user=request.user)
            .values_list('movie_id', flat=True)
        )

        try:
            mp3_obj = MP3.objects.latest('created_at')
            mp3_file = mp3_obj.file.url
        except MP3.DoesNotExist:
            mp3_file = None

        mp3_to_play = mp3_file if not request.session.get('mp3_played', False) else None
        request.session['mp3_played'] = True

        show_welcome = request.session.get('show_welcome', False)
        request.session['show_welcome'] = False

        # BETA HOME (oxirgi versiyani sinab ko'rish) — yoqilgan va muddati
        # tugamagan bo'lsa, home_vip.html shabloni ishlatiladi
        user_settings, _ = UserSettings.objects.get_or_create(user=request.user)
        if user_settings.beta_home_on:
            if user_settings.beta_home_expire and user_settings.beta_home_expire > timezone.now():
                template_name = 'home_vip.html'
            else:
                user_settings.beta_home_on = False
                user_settings.save(update_fields=['beta_home_on'])

    # ================= SCHEDULE =================
    schedule_list = list(AnimeSchedule.objects.filter(is_active=True))

    # ================= CONTEXT =================
    context = {
        'movies': movies,
        'hero_movies': hero_movies,
        'recommended_movies': recommended_movies,
        'categories': categories,

        'stories': stories,
        'seen_stories': seen_stories,

        'mp3_file': mp3_to_play,
        'total_users': User.objects.count(),
        'user_id': request.user.id if request.user.is_authenticated else None,
        'fav_ids': fav_ids,
        'schedule_list': schedule_list,
        'show_welcome': show_welcome,

        'daily_movies': daily_movies,
        'all_movies_beta': all_movies_beta,
    }

    return render(request, template_name, context)






# =======================
# MOVIE DETAIL
# =======================
@login_required
def movie_detail(request, id):
    movie = get_object_or_404(
        Movie.objects.prefetch_related('episodes', 'frames'),
        id=id
    )

    if request.method == "POST":
        text = request.POST.get("comment", "").strip()
        parent_id = request.POST.get("parent_id")
        if text:
            from .models import MovieComment, Notice
            parent_comment = None
            if parent_id:
                parent_comment = MovieComment.objects.filter(id=parent_id, movie=movie).first()
                # Agar javob berilayotgan izoh o'zi ham javob bo'lsa (2-daraja),
                # uni eng tepadagi asosiy izohga "yassilaymiz" — shu orqali
                # barcha javoblar bitta ro'yxatda va bitta hisoblagichda chiqadi.
                if parent_comment and parent_comment.parent_id:
                    parent_comment = parent_comment.parent

            new_comment = MovieComment.objects.create(
                movie=movie, user=request.user, text=text, parent=parent_comment
            )
            award_bst(request.user, 'movie_comment', movie.id)

            if parent_comment and parent_comment.user != request.user:
                Notice.objects.create(
                    notice_type='reply',
                    created_by=request.user,
                    target_user=parent_comment.user,
                    title=f"{request.user.username} sizning izohingizga javob berdi",
                    message=text,
                    related_movie_comment=new_comment,
                )
        return redirect('movie_detail', id=movie.id)

    episodes = movie.episodes.all().order_by('episode_number')

    # Increment views remotely safely
    Movie.objects.filter(id=id).update(views_count=F('views_count') + 1)
    movie.refresh_from_db()

    # Add to watch history
    from .models import WatchHistory, FavoriteAnime

    episode_id = request.GET.get('episode')
    selected_episode = None
    if episode_id:
        selected_episode = episodes.filter(id=episode_id).first()
    if not selected_episode:
        selected_episode = episodes.last()

    WatchHistory.objects.update_or_create(
        user=request.user, movie=movie,
        defaults={'last_watched': timezone.now(), 'last_episode': selected_episode}
    )

    # ⬇️ YANGI — statistika uchun ko'rilgan qismni saqlaymiz
    if selected_episode:
        WatchedEpisode.objects.get_or_create(
            user=request.user, movie=movie, episode=selected_episode
        )

    # Check if favorited
    is_favorited = FavoriteAnime.objects.filter(user=request.user, movie=movie).exists()

    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    tier = vip_data.get_tier()

    # Old premium fallback + new tier logic
    is_staff_or_admin = request.user.is_staff or request.user.is_admin_user
    real_minimum_tier = movie.minimum_tier
    if movie.is_premium and real_minimum_tier == 'basic':
        real_minimum_tier = 'premium'

    has_access = is_staff_or_admin or vip_data.has_access(real_minimum_tier)

    tier_labels = dict(Movie.TIER_CHOICES)
    required_tier_label = tier_labels.get(real_minimum_tier, real_minimum_tier)

    # Qo'shimcha cheklovlar xususiyatlari
    show_ads = (tier == 'basic') and not is_staff_or_admin
    can_download = (tier in ['premium', 'vip']) or is_staff_or_admin
    max_quality = '480p'
    if tier == 'premium' or is_staff_or_admin:
        max_quality = '1080p'
    if tier == 'vip' or is_staff_or_admin:
        max_quality = '4K'

    # Faqat asosiy (parent yo'q) izohlarni olish, javoblarni ichida tayyorlab qo'yish
    tz = ZoneInfo('Asia/Tashkent')
    comments = (
        movie.comments
        .filter(parent__isnull=True)
        .select_related('user', 'user__avatar')
        .prefetch_related('replies__user', 'replies__user__avatar')
    )
    for c in comments:
        c.local_created_at = localtime(c.created_at, tz)
        for r in c.replies.all():
            r.local_created_at = localtime(r.created_at, tz)

    # Izohdan keyin ko'rsatiladigan 2 ta random anime
    import random
    random_pool = list(
        Movie.objects.exclude(id=movie.id).order_by('?')[:10]
    )
    random_movies = random.sample(random_pool, min(2, len(random_pool)))

    # ===== QISM HAJMI (MB) =====   ⬅️ MANA SHU 5 QATOR YETISHMAYAPTI
    first_ep = episodes.first()
    if first_ep:
        current_episode_size = first_ep.size_display()
    else:
        current_episode_size = movie.size_display()

    return render(request, 'movie_detail.html', {
        'movie': movie,
        'episodes': episodes,
        'has_access': has_access,
        'is_favorited': is_favorited,
        'required_tier_label': required_tier_label,
        'show_ads': show_ads,
        'can_download': can_download,
        'max_quality': max_quality,
        'user_tier': tier,
        'comments': comments,
        'random_movies': random_movies,
        'current_episode_size': current_episode_size,
    })


# =======================
# MOVIE COMMENT — DELETE
# =======================
@login_required
def delete_comment(request, comment_id):
    from .models import MovieComment
    comment = get_object_or_404(MovieComment, id=comment_id)

    is_owner = comment.user == request.user
    is_admin = request.user.is_staff or request.user.is_superuser or request.user.is_admin_user

    if not (is_owner or is_admin):
        messages.error(request, "Bu izohni o'chirishga ruxsatingiz yo'q")
        return redirect('movie_detail', id=comment.movie_id)

    movie_id = comment.movie_id
    comment.delete()
    return redirect('movie_detail', id=movie_id)


# =======================
# FAVORITE TOGGLE
# =======================
@login_required
def toggle_favorite(request, movie_id):
    from .models import FavoriteAnime
    movie = get_object_or_404(Movie, id=movie_id)
    fav, created = FavoriteAnime.objects.get_or_create(user=request.user, movie=movie)
    if not created:
        fav.delete()
        is_favorited = False
    else:
        is_favorited = True
    return JsonResponse({'is_favorited': is_favorited})


# =======================
# FAVORITES PAGE
# =======================
@login_required
def favorites_page(request):
    from .models import FavoriteAnime
    favs = FavoriteAnime.objects.filter(user=request.user).select_related('movie').order_by('-created_at')
    # Use Paginator if needed, but for now just pass list
    movies = [f.movie for f in favs]
    fav_ids = [m.id for m in movies]
    return render(request, 'anime_catalog.html', {
        'movies': movies,
        'page_title': "Saqlangan Animelar",
        'fav_ids': fav_ids,
    })


# =======================
# WATCH HISTORY PAGE
# =======================
@login_required
def watch_history_page(request):
    from .models import WatchHistory, FavoriteAnime
    hist = WatchHistory.objects.filter(user=request.user).select_related('movie').order_by('-last_watched')
    movies = [h.movie for h in hist]
    fav_ids = list(FavoriteAnime.objects.filter(user=request.user).values_list('movie_id', flat=True))
    return render(request, 'anime_catalog.html', {
        'movies': movies,
        'page_title': "Ko'rishlar Tarixi",
        'fav_ids': fav_ids,
    })


# =======================
# USERNAME CHECK
# =======================
def check_username(request):
    username = request.GET.get('username', '').strip()
    exists = CustomUser.objects.filter(username=username).exists()
    return JsonResponse({'exists': exists})

# =======================
# PUSH NOTIFICATION — OBUNA SAQLASH VA YUBORISH
# =======================
import threading

def _send_webpush_worker(sub_id, endpoint, p256dh, auth, payload):
    try:
        webpush(
            subscription_info={
                "endpoint": endpoint,
                "keys": {"p256dh": p256dh, "auth": auth}
            },
            data=payload,
            vapid_private_key=settings.VAPID_PRIVATE_KEY,
            vapid_claims={"sub": f"mailto:{settings.VAPID_ADMIN_EMAIL}"}
        )
    except WebPushException as ex:
        # 404 yoki 410 = obuna eskirgan / bekor qilingan, bazadan o'chiramiz
        if ex.response is not None and ex.response.status_code in (404, 410):
            PushSubscription.objects.filter(id=sub_id).delete()
        else:
            print("Push xatosi:", ex)
    except Exception as e:
        print("Push umumiy xatosi:", e)

@login_required
def save_push_subscription(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)

    try:
        data = json.loads(request.body)
        endpoint = data['endpoint']
        keys = data['keys']

        PushSubscription.objects.update_or_create(
            endpoint=endpoint,
            defaults={
                'user': request.user,
                'p256dh': keys['p256dh'],
                'auth': keys['auth'],
            }
        )
        return JsonResponse({'status': 'ok'})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)


def send_push_notification(user, title, body, url='/notice/'):
    """Bitta foydalanuvchining barcha qurilmalariga (Chrome/telefon) push yuborish"""
    payload = json.dumps({"title": title, "body": body, "url": url})
    subs = list(PushSubscription.objects.filter(user=user).values('id', 'endpoint', 'p256dh', 'auth'))
    for s in subs:
        t = threading.Thread(
            target=_send_webpush_worker,
            args=(s['id'], s['endpoint'], s['p256dh'], s['auth'], payload),
            daemon=True
        )
        t.start()


def send_broadcast_push_notification(title, body, url='/notice/'):
    """Barcha obuna bo'lgan foydalanuvchilarning telefon/kompyuteriga ommaviy push yuborish"""
    payload = json.dumps({"title": title, "body": body, "url": url})
    subs = list(PushSubscription.objects.all().values('id', 'endpoint', 'p256dh', 'auth'))
    for s in subs:
        t = threading.Thread(
            target=_send_webpush_worker,
            args=(s['id'], s['endpoint'], s['p256dh'], s['auth'], payload),
            daemon=True
        )
        t.start()


@login_required
def send_test_push_api(request):
    """Foydalanuvchining o'z telefoniga sinov uchun push bildirishnoma yuborish"""
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)

    subs_count = PushSubscription.objects.filter(user=request.user).count()
    if subs_count == 0:
        return JsonResponse({
            'status': 'error',
            'message': "Sizning qurilmangiz hali obuna bo'lmagan. Iltimos, avval 'Yoqish' tugmasini bosib ruxsat bering."
        }, status=400)

    send_push_notification(
        user=request.user,
        title="🔔 BESTMEDIA TEST",
        body="Tabriklaymiz! Sizning telefoningizda Push bildirishnomalar 100% ishlamoqda! 🎉",
        url="/notice/"
    )
    return JsonResponse({
        'status': 'ok',
        'count': subs_count,
        'message': f"Test xabar {subs_count} ta qurilmangizga yuborildi! 1-2 soniyada telefoningiz tepasida paydo bo'ladi."
    })


# =======================
# PROFILE
# =======================
PW_MIN_LEN = 6
PW_MAX_FAILS = 5          # shuncha xato urinishdan keyin
PW_LOCK_SECONDS = 300     # 5 daqiqa bloklanadi


def _pw_locked_seconds(request):
    until = request.session.get('pw_lock_until', 0)
    left = int(until - timezone.now().timestamp())
    return left if left > 0 else 0


def _pw_register_fail(request):
    fails = request.session.get('pw_fails', 0) + 1
    if fails >= PW_MAX_FAILS:
        request.session['pw_fails'] = 0
        request.session['pw_lock_until'] = timezone.now().timestamp() + PW_LOCK_SECONDS
    else:
        request.session['pw_fails'] = fails


def _pw_reset_fails(request):
    request.session.pop('pw_fails', None)
    request.session.pop('pw_lock_until', None)


@login_required(login_url='login')
def profile_check_password(request):
    """AJAX: hozirgi parol to'g'rimi? (parol almashtirish oynasi 1-qadami)"""
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'POST talab qilinadi'}, status=405)

    left = _pw_locked_seconds(request)
    if left:
        return JsonResponse(
            {'ok': False, 'error': f"Juda ko'p xato urinish. {left // 60 + 1} daqiqadan keyin urinib ko'ring."},
            status=429
        )

    old = request.POST.get('old_password', '')
    if request.user.check_password(old):
        _pw_reset_fails(request)
        return JsonResponse({'ok': True})

    _pw_register_fail(request)
    return JsonResponse({'ok': False, 'error': "Parol noto'g'ri."}, status=400)


def _handle_password_change(request):
    user = request.user

    left = _pw_locked_seconds(request)
    if left:
        messages.error(request, f"Juda ko'p xato urinish. {left // 60 + 1} daqiqadan keyin urinib ko'ring.")
        return redirect('profile')

    old = request.POST.get('old_password', '')
    new1 = request.POST.get('new_password1', '')
    new2 = request.POST.get('new_password2', '')

    if not user.check_password(old):
        _pw_register_fail(request)
        messages.error(request, "Hozirgi parol noto'g'ri.")
    elif len(new1) < PW_MIN_LEN:
        messages.error(request, f"Yangi parol kamida {PW_MIN_LEN} ta belgidan iborat bo'lsin.")
    elif new1 != new2:
        messages.error(request, "Yangi parollar bir xil emas.")
    elif new1 == old:
        messages.error(request, "Yangi parol hozirgisidan farq qilishi kerak.")
    else:
        user.set_password(new1)
        user.save()
        update_session_auth_hash(request, user)   # foydalanuvchi akkauntdan chiqib ketmasin
        _pw_reset_fails(request)
        AccountHistory.objects.create(user=user, text="Login kod (parol) o'zgartirildi 🔒")
        messages.success(request, "Login kod muvaffaqiyatli o'zgartirildi!")

    return redirect('profile')


@login_required(login_url='login')
def profile(request):
    from .models import WatchHistory, UserBalance

    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    balance, _ = UserBalance.objects.get_or_create(user=request.user)
    avatars = ProfileAvatar.objects.all().order_by('-created_at')

    if request.method == 'POST':
        action = request.POST.get('action', 'save_profile')

        # ---- AJAX: hozirgi parol to'g'rimi? ----
        if action == 'check_password':
            return profile_check_password(request)

        # ---- Login kod (parol) o'zgartirish ----
        if action == 'change_password':
            return _handle_password_change(request)

        # ---- Profil bo'limi: avatar, ism, familya ----
        avatar_id = request.POST.get('avatar_id')
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()

        user = request.user
        updated = False

        if avatar_id:
            try:
                selected_avatar = ProfileAvatar.objects.get(id=avatar_id)
                user.avatar = selected_avatar
                updated = True
            except (ProfileAvatar.DoesNotExist, ValueError):
                messages.error(request, "Maxsus profil rasmi topilmadi.")

        if first_name != user.first_name:
            user.first_name = first_name
            updated = True

        if last_name != user.last_name:
            user.last_name = last_name
            updated = True

        if updated:
            user.save()
            messages.success(request, "Profillingiz muvaffaqiyatli saqlandi!")

        return redirect('profile')

    # ===== Oxirgi ko'rilgan 3 ta anime (qism va vaqt bilan) =====
    tz = ZoneInfo('Asia/Tashkent')
    last_watched_history = (
        WatchHistory.objects
        .filter(user=request.user)
        .select_related('movie', 'last_episode')
        .order_by('-last_watched')[:3]
    )
    for w in last_watched_history:
        w.local_time = localtime(w.last_watched, tz)

    vip_expire_local = localtime(vip_data.vip_expire, tz) if vip_data.vip_active() else None

    # ===== PREMIUM PROFIL DIZAYN =====
    p_settings, _ = UserSettings.objects.get_or_create(user=request.user)
    profile_bg_url = None
    menu_images = []
    if p_settings.premium_profile_on and _is_premium_user(request.user):
        imgs = PROFILE_BG_IMAGES.get(p_settings.premium_profile_cat, PROFILE_BG_IMAGES['auto'])
        idx = p_settings.premium_profile_bg_idx if p_settings.premium_profile_bg_idx < len(imgs) else 0
        profile_bg_url = imgs[idx]
        if p_settings.premium_profile_menu_on:
            menu_images = PROFILE_MENU_IMAGES

    context = {
        'total_users': CustomUser.objects.count(),
        'vip_active': vip_data.vip_active(),
        'user_tier': vip_data.get_tier(),
        'avatars': avatars,
        'balance': balance,

        'last_watched_history': last_watched_history,
        'user_level': request.user.get_level(),
        'watched_count': request.user.watched_count(),
        'profile_bg_url': profile_bg_url,
        'menu_images': menu_images,

        'joined_local': localtime(request.user.date_joined, tz),
        'days_joined': request.user.days_since_joined(),
        'vip_expire_local': vip_expire_local,
        'public_profile_url': request.build_absolute_uri(
            reverse('public_profile', args=[request.user.username])
        ),
    }
    return render(request, 'profile.html', context)




# =======================
# MAKE VIP
# =======================
@login_required
def make_vip(request, user_id):
    if not request.user.is_staff and not request.user.is_admin_user:
        return redirect('profile')

    user = get_object_or_404(CustomUser, id=user_id)

    vip_record, created = VipUser.objects.get_or_create(user=user)
    vip_record.is_vip = True
    vip_record.vip_expire = timezone.now() + timedelta(days=30)
    vip_record.save()

    return redirect('profile')


# =======================
# SEARCH
# =======================
def search(request):
    query = request.GET.get('q', '').strip()
    if query:
        movies = Movie.objects.filter(title__icontains=query)
    else:
        movies = Movie.objects.all()

    fav_ids = []
    if request.user.is_authenticated:
        from .models import FavoriteAnime
        fav_ids = list(FavoriteAnime.objects.filter(user=request.user).values_list('movie_id', flat=True))

    no_results_media = NoResultsMedia.objects.filter(is_active=True).first()

    return render(request, 'search.html', {
        'movies': movies,
        'query': query,
        'fav_ids': fav_ids,
        'no_results_media': no_results_media,
    })


# =======================
# CATALOG
# =======================
def anime_catalog(request):
    movies = Movie.objects.select_related('category').prefetch_related('episodes').order_by('-created_at')
    paginator = Paginator(movies, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    fav_ids = []
    if request.user.is_authenticated:
        from .models import FavoriteAnime
        fav_ids = list(FavoriteAnime.objects.filter(user=request.user).values_list('movie_id', flat=True))

    return render(request, 'anime_catalog.html', {
        'page_obj': page_obj,
        'movies': page_obj.object_list,
        'fav_ids': fav_ids,
    })


# =======================
# CHAT
# =======================
@login_required
def chat(request):
    tz = ZoneInfo('Asia/Tashkent')
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)


    messages_count = ChatMessage.objects.count()
    has_more = messages_count > 40

    messages_list = list(
        ChatMessage.objects.select_related(
            'user', 'reply_to', 'reply_to_news', 'user__avatar', 'user__vip_data'
        ).order_by('-created_at')[:200])
    messages_list.reverse()

    for msg in messages_list:
        msg.local_created_at = localtime(msg.created_at, tz)

    # YANGI — yangilikdan "javob yozish" orqali kelingan bo'lsa
    reply_news_obj = None
    reply_news_id = request.GET.get('reply_news')
    if reply_news_id and reply_news_id.isdigit():
        reply_news_obj = AnimeNews.objects.filter(id=reply_news_id).first()

    if request.method == "POST":
        if request.user.is_banned:
            messages.error(request, "Siz yozolmaysiz")
            return redirect('chat')

        text = request.POST.get("message", "").strip()
        if len(text) > 2000:
            messages.error(request, "Xabar hajmi 2000 belgidan oshmasligi kerak")
            return redirect('chat')

        reply_to_id = request.POST.get("reply_to")
        reply_to_news_id = request.POST.get("reply_to_news")   # YANGI
        reply_to_msg = None
        reply_to_news = None                                    # YANGI

        if reply_to_id:
            try:
                reply_to_msg = ChatMessage.objects.get(id=int(reply_to_id))
            except:
                pass

        if reply_to_news_id and reply_to_news_id.isdigit():      # YANGI
            reply_to_news = AnimeNews.objects.filter(id=reply_to_news_id).first()

        if text:
            new_msg = ChatMessage.objects.create(
                user=request.user,
                message=text,
                created_at=timezone.now(),
                reply_to=reply_to_msg,
                reply_to_news=reply_to_news,                      # YANGI
            )
            award_bst(request.user, 'chat_daily', _tz_today())
            if reply_to_msg and reply_to_msg.user != request.user:
                Notice.objects.create(
                    notice_type='reply',
                    created_by=request.user,
                    target_user=reply_to_msg.user,
                    title=f"{request.user.username} sizga javob berdi",
                    message=text,
                    related_chat_message=new_msg,
                )
                # YANGI — push notification yuborish
                send_push_notification(
                    user=reply_to_msg.user,
                    title=f"{request.user.username} sizga javob berdi",
                    body=text[:100],
                    url='/chat/'
                )
        return redirect('chat')

    return render(request, 'chat.html', {
        'messages': messages_list,
        'has_more': has_more,
        'user_tier': vip_data.get_tier(),
        'vip_active': vip_data.vip_active(),
        'reply_news_obj': reply_news_obj,   # YANGI
    })


# =======================
# CHAT API (Load older messages)
# =======================
@login_required
def chat_messages_api(request):
    tz = ZoneInfo('Asia/Tashkent')
    before_id = request.GET.get('before')
    try:
        limit = int(request.GET.get('limit', 20))
    except ValueError:
        limit = 20

    qs = ChatMessage.objects.select_related(
        'user', 'user__avatar', 'user__vip_data', 'reply_to', 'reply_to_news'   # reply_to_news qo'shildi
    ).order_by('-created_at')
    if before_id and before_id.isdigit():
        qs = qs.filter(id__lt=before_id)

    messages_list = list(qs[:limit])
    messages_list.reverse()

    data = []
    for msg in messages_list:
        reply_data = None
        if msg.reply_to:
            reply_data = {
                'id': msg.reply_to.id,
                'username': msg.reply_to.user.username,
                'message': msg.reply_to.message,
                'is_vip': hasattr(msg.reply_to.user, 'vip_data') and msg.reply_to.user.vip_data.vip_active(),
            }

        # YANGI
        reply_news_data = None
        if msg.reply_to_news:
            reply_news_data = {
                'id': msg.reply_to_news.id,
                'title': msg.reply_to_news.title,
                'image_url': msg.reply_to_news.image.url if msg.reply_to_news.image else None,
            }

        avatar_url = msg.user.avatar.image.url if getattr(msg.user, 'avatar', None) and msg.user.avatar.image else None

        data.append({
            'id': msg.id,
            'message': msg.message,
            'username': msg.user.username,
            'display_name': msg.user.display_name(),
            'avatar_url': avatar_url,
            'date': localtime(msg.created_at, tz).strftime('%d.%m.%Y'),   # eslatma: kodingizda buni tekshiring, agar yo'q bo'lsa qo'shing
            'time': localtime(msg.created_at, tz).strftime('%H:%M'),
            'edited': msg.edited,
            'is_own': msg.user == request.user,
            'is_admin': msg.user.is_admin_user,
            'is_vip': hasattr(msg.user, 'vip_data') and msg.user.vip_data.vip_active(),
            'reply_to': reply_data,
            'reply_to_news': reply_news_data,   # YANGI
            'can_edit': (msg.user == request.user) or request.user.is_admin_user,
            'can_ban': request.user.is_admin_user and not msg.user.is_admin_user,
            'user_id': msg.user.id
        })

    return JsonResponse({'messages': data})

# =======================
# CHAT: USER MINI PROFIL (avatar bosilganda)
# =======================
@login_required
def user_mini_profile_api(request, user_id):
    from .models import WatchHistory, UserSettings

    target_user = get_object_or_404(CustomUser, id=user_id)
    vip_data, _ = VipUser.objects.get_or_create(user=target_user)
    target_settings, _ = UserSettings.objects.get_or_create(user=target_user)

    last_watched_qs = (
        WatchHistory.objects
        .filter(user=target_user)
        .select_related('movie')
        .order_by('-last_watched')[:2]
    )
    last_watched = []
    for w in last_watched_qs:
        m = w.movie
        last_watched.append({
            'id': m.id,
            'title': m.title,
            'image_url': m.image.url if m.image else None,
            'release_year': m.release_year,
        })

    avatar_url = None
    if getattr(target_user, 'avatar', None) and target_user.avatar.image:
        avatar_url = target_user.avatar.image.url

    # YANGI — PREMIUM VIP BOX
    vip_box_on = target_settings.premium_vip_box_on and vip_data.vip_active()

    vip_expire_text = None
    if vip_box_on and target_settings.vip_box_show_vip_expire and vip_data.vip_expire:
        vip_expire_text = localtime(
            vip_data.vip_expire, ZoneInfo('Asia/Tashkent')
        ).strftime('%d.%m.%Y')

    vip_video = None
    if vip_box_on:
        if target_settings.vip_box_video and target_settings.vip_box_video.is_active and target_settings.vip_box_video.video:
            vip_video = target_settings.vip_box_video
        else:
            vip_video = VipThankVideo.objects.filter(is_active=True).first()
    vip_video_url = vip_video.video.url if (vip_box_on and vip_video and vip_video.video) else None

    return JsonResponse({
        'id': target_user.id,
        'username': target_user.username,
        'display_name': target_user.display_name(),
        'first_name': target_user.first_name or "Kiritilmagan",
        'last_name': target_user.last_name or "Kiritilmagan",
        'date_joined': localtime(target_user.date_joined, ZoneInfo('Asia/Tashkent')).strftime('%d.%m.%Y'),
        'avatar_url': avatar_url,
        'tier': vip_data.get_tier(),
        'is_admin': target_user.is_admin_user,
        'level': target_user.get_level(),
        'watched_count': target_user.watched_count(),
        'last_watched': last_watched,

        # YANGI
        'vip_box_on': vip_box_on,
        'vip_box_show_recent_anime': target_settings.vip_box_show_recent_anime,
        'vip_expire_text': vip_expire_text,
        'vip_video_url': vip_video_url,
    })


# =======================
# EDIT MESSAGE
# =======================
@login_required
def edit_message(request, message_id):
    msg = get_object_or_404(ChatMessage, id=message_id)

    if request.user != msg.user and not request.user.is_admin_user:
        messages.error(request, "Ruxsat yo‘q")
        return redirect('chat')

    if request.method == "POST":
        new_text = request.POST.get("message", "").strip()
        if new_text and len(new_text) <= 2000:
            msg.message = new_text
            msg.edited = True
            msg.save()

    return redirect('chat')


# =======================
# DELETE MESSAGE
# =======================
@login_required
def delete_message(request, message_id):
    msg = get_object_or_404(ChatMessage, id=message_id)

    if request.user != msg.user and not request.user.is_admin_user:
        messages.error(request, "Ruxsat yo‘q")
        return redirect('chat')

    msg.delete()
    return redirect('chat')


# =======================
# BAN USER
# =======================
@login_required
def ban_user(request, user_id):
    if not request.user.is_admin_user:
        return redirect('chat')

    user_to_ban = get_object_or_404(CustomUser, id=user_id)

    if not user_to_ban.is_admin_user:
        user_to_ban.is_banned = True
        user_to_ban.save()

    return redirect('chat')


# =======================
# PREMIUM PAGE
# =======================
@login_required(login_url='login')
def premium_page(request):
    if request.method == 'POST':
        plan = request.POST.get('plan')
        receipt_image = request.FILES.get('receipt_image')
        if not plan or not receipt_image:
            messages.error(request, "Iltimos, obuna turini va to'lov chekini yuklang.")
        else:
            if SubscriptionReceipt.objects.filter(user=request.user, is_approved=False, is_rejected=False).exists():
                messages.warning(request, "Sizda allaqon ko'rib chiqilayotgan so'rov bor. Iltimos kuting.")
            else:
                SubscriptionReceipt.objects.create(
                    user=request.user,
                    plan=plan,
                    image=receipt_image
                )
                messages.success(request, "So'rovingiz yuborildi! Admin tez orada tasdiqlaydi.")
        return redirect('premium_page')

    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    return render(request, 'premium.html', {'vip_data': vip_data})



def aloqa(request):
    context = {
        "title": "Aloqa"
    }
    return render(request, "aloqa.html", context)


# =======================
# NEWS FEED (HOME PAGE)
# =======================
def news_feed(request):
    news_qs = AnimeNews.objects.all().order_by('-created_at')
    paginator = Paginator(news_qs, NEWS_PAGE_SIZE)
    page_obj = paginator.get_page(1)

    liked_ids = set()
    if request.user.is_authenticated:
        liked_ids = set(
            NewsLike.objects.filter(user=request.user, news__in=page_obj.object_list)
            .values_list('news_id', flat=True)
        )

    return render(request, 'news.html', {
        'news_list': page_obj.object_list,
        'liked_ids': liked_ids,
        'has_more': page_obj.has_next(),
    })


# =======================
# NEWS — LOAD MORE (infinite scroll uchun AJAX)
# =======================
def news_load_more(request):
    page_number = request.GET.get('page', 2)
    news_qs = AnimeNews.objects.all().order_by('-created_at')
    paginator = Paginator(news_qs, NEWS_PAGE_SIZE)
    page_obj = paginator.get_page(page_number)

    liked_ids = set()
    if request.user.is_authenticated:
        liked_ids = set(
            NewsLike.objects.filter(user=request.user, news__in=page_obj.object_list)
            .values_list('news_id', flat=True)
        )

    html = render_to_string('news_cards.html', {
        'news_list': page_obj.object_list,
        'liked_ids': liked_ids,
    }, request=request)

    return JsonResponse({
        'html': html,
        'has_more': page_obj.has_next(),
    })
# =======================
# NEWS DETAIL PAGE
# =======================
def news_detail(request, pk):
    news = get_object_or_404(AnimeNews, pk=pk)

    is_liked = False
    if request.user.is_authenticated:
        is_liked = NewsLike.objects.filter(
            user=request.user,
            news_id=pk
        ).exists()

    # Rasm hajmi (bayt)
    image_size = None
    if news.image:
        try:
            image_size = news.image.size
        except Exception:
            image_size = None

    # Ulashish uchun to'liq havola: domain/news/<id>/
    share_url = request.build_absolute_uri(reverse('news_detail', args=[news.id]))

    return render(request, 'news_detail.html', {
        'news': news,
        'is_liked': is_liked,
        'total_likes': news.likes.count(),
        'image_size': image_size,
        'share_url': share_url,
    })

# =======================
# LIKE / UNLIKE (TOGGLE)
# =======================
@login_required
def toggle_like(request, pk):
    news = get_object_or_404(AnimeNews, pk=pk)

    like_obj, created = NewsLike.objects.get_or_create(
        user=request.user,
        news=news
    )
    if created:
        award_bst(request.user, 'news_like', news.pk)

    if not created:
        like_obj.delete()
        liked = False
    else:
        liked = True

    return JsonResponse({
        "liked": liked,
        "total_likes": NewsLike.objects.filter(news=news).count()
    })





# =======================
# STORY OCHISH (VIEW PAGE)
# =======================
def story_view(request, story_id):
    story = get_object_or_404(Story, id=story_id, is_active=True)

    if story.expires_at and story.expires_at < timezone.now():
        return redirect('home')

    if request.user.is_authenticated:
        StoryView.objects.get_or_create(user=request.user, story=story)

    return render(request, 'story_view.html', {
        'story': story
    })


# =======================
# AJAX: STORY SEEN
# =======================
@login_required
def mark_story_seen(request, story_id):
    story = get_object_or_404(Story, id=story_id)

    obj, created = StoryView.objects.get_or_create(
        user=request.user,
        story=story
    )

    return JsonResponse({
        'status': 'ok',
        'created': created,
        'views_count': story.views.count()
    })

def get_story_list():
    return list(
        Story.objects.filter(
            is_active=True,
            expires_at__gt=timezone.now()
        ).order_by('created_at')
    )


def next_story_view(request, story_id):
    stories = get_story_list()

    for i, s in enumerate(stories):
        if s.id == story_id:
            if i + 1 < len(stories):
                return redirect('story_view', story_id=stories[i + 1].id)
            else:
                return redirect('home')

    return redirect('home')


def prev_story_view(request, story_id):
    stories = get_story_list()

    for i, s in enumerate(stories):
        if s.id == story_id:
            if i - 1 >= 0:
                return redirect('story_view', story_id=stories[i - 1].id)
            else:
                return redirect('home')

    return redirect('home')




# =======================
# REELBEST — YAGONA FEED SAHIFA (video shu yerning o'zida ijro bo'ladi)
# =======================
@login_required
def reelbest_page(request, reel_id=None):
    reels = ReelBest.objects.select_related('movie', 'user').order_by('-created_at')
    liked_ids = set(
        ReelBestLike.objects.filter(user=request.user).values_list('reel_id', flat=True)
    )

    # Agar /reels/<id>/ orqali kirilgan bo'lsa — feed o'sha reelga scroll bo'ladi
    initial_reel_id = None
    if reel_id and reels.filter(id=reel_id).exists():
        initial_reel_id = reel_id

    return render(request, 'reelbest.html', {
        'reels': reels,
        'liked_ids': liked_ids,
        'initial_reel_id': initial_reel_id,
    })


@login_required
def reelbest_toggle_like(request, reel_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)

    reel = get_object_or_404(ReelBest, id=reel_id)
    like, created = ReelBestLike.objects.get_or_create(user=request.user, reel=reel)

    if not created:
        like.delete()
        liked = False
    else:
        liked = True
        award_bst(request.user, 'reel_like', reel.id)


    return JsonResponse({'liked': liked, 'total_likes': reel.likes.count()})


@login_required
def reelbest_add_comment(request, reel_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)

    reel = get_object_or_404(ReelBest, id=reel_id)
    text = request.POST.get('text', '').strip()
    parent_id = request.POST.get('parent_id')

    if not text:
        return JsonResponse({'error': "Izoh bo'sh bo'lmasin"}, status=400)

    reply_to = None
    if parent_id:
        reply_to = ReelBestComment.objects.filter(id=parent_id, reel=reel).first()
        # Agar javob berilayotgan izoh o'zi ham javob bo'lsa (2-daraja),
        # uni eng tepadagi asosiy izohga "yassilaymiz" — shunda barcha
        # javoblar bitta ro'yxatda, bitta izoh ostida chiqadi.
        if reply_to and reply_to.reply_to_id:
            reply_to = reply_to.reply_to

    comment = ReelBestComment.objects.create(
        reel=reel, user=request.user, text=text, reply_to=reply_to
    )
    award_bst(request.user, 'reel_comment', reel.id)

    avatar_url = None
    if getattr(request.user, 'avatar', None) and request.user.avatar.image:
        avatar_url = request.user.avatar.image.url

    return JsonResponse({
        'status': 'ok',
        'comment': {
            'id': comment.id,
            'user': request.user.username,
            'text': comment.text,
            'time': comment.created_at.strftime('%H:%M'),
            'avatar': avatar_url,
            'parent_id': reply_to.id if reply_to else None,
        },
        'total_comments': reel.comments.count(),
    })


@login_required
def reelbest_comments_api(request, reel_id):
    top_comments = (
        ReelBestComment.objects
        .select_related('user', 'user__avatar')
        .filter(reel_id=reel_id, reply_to__isnull=True)
        .prefetch_related('replies__user', 'replies__user__avatar')
        .order_by('created_at')
    )

    def serialize(c):
        avatar_url = None
        if getattr(c.user, 'avatar', None) and c.user.avatar.image:
            avatar_url = c.user.avatar.image.url
        return {
            'id': c.id,
            'user': c.user.username,
            'text': c.text,
            'time': c.created_at.strftime('%H:%M'),
            'avatar': avatar_url,
        }

    data = []
    for c in top_comments:
        item = serialize(c)
        item['replies'] = [serialize(r) for r in c.replies.all().order_by('created_at')]
        data.append(item)

    return JsonResponse({'comments': data})


@login_required
def reelbest_view_increment(request, reel_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    ReelBest.objects.filter(id=reel_id).update(views_count=F('views_count') + 1)
    return JsonResponse({'ok': True})



def sifat(request):
    return redirect('sifat.html')




# ========================
# views.py ga QO'SHING
# ========================
# Import qatoriga qo'shing:
#   from .models import UserSettings

BG_COLORS = [
    {'name': 'Qora',           'value': '#0a0a0f',   'css': '#0a0a0f'},
    {'name': 'Qoʻngʻir qora',  'value': '#0d0d0d',   'css': '#0d0d0d'},
    {'name': 'To\'q ko\'k',    'value': '#050d1a',   'css': '#050d1a'},
    {'name': 'Chuqur ko\'k',   'value': '#060b18',   'css': 'linear-gradient(135deg,#060b18,#0a0f22)'},
    {'name': 'Qoʻngʻir',       'value': '#120a06',   'css': '#120a06'},
    {'name': 'Qizil-qora',     'value': '#120a0f',   'css': '#120a0f'},
    {'name': 'Roʻza-qora',     'value': '#180810',   'css': 'linear-gradient(135deg,#180810,#0d0510)'},
    {'name': 'Binafsha-qora',  'value': '#0a0818',   'css': 'linear-gradient(135deg,#0a0818,#120a1f)'},
    {'name': 'Yashil-qora',    'value': '#060f0a',   'css': '#060f0a'},
    {'name': 'Kulrang',        'value': '#101014',   'css': '#101014'},
]


@login_required(login_url='login')
def settings_general(request):
    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        settings_obj.theme         = request.POST.get('theme', 'dark')
        settings_obj.bg_color      = request.POST.get('bg_color', '#0a0a0f')
        settings_obj.bg_color_custom = request.POST.get('bg_color_custom', '#0a0a0f')
        settings_obj.tabbar_on     = request.POST.get('tabbar_on', '0') == '1'
        settings_obj.save()

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'ok': True})
        return redirect('settings_general')

    return render(request, 'boshqaruv/umumiynazorat.html', {
        'settings':   settings_obj,
        'bg_colors':  BG_COLORS,
        'active_section': 'general',
    })


@login_required(login_url='login')
def settings_telegram(request):
    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        settings_obj.telegram_username  = request.POST.get('telegram_username', '').strip()
        settings_obj.telegram_chat_id   = request.POST.get('telegram_chat_id', '').strip()
        settings_obj.telegram_bot_token = request.POST.get('telegram_bot_token', '').strip()
        settings_obj.telegram_notify_on = request.POST.get('telegram_notify_on', '0') == '1'
        settings_obj.save()

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'ok': True})
        return redirect('settings_telegram')

    return render(request, 'boshqaruv/telegram.html', {
        'settings':       settings_obj,
        'active_section': 'telegram',
    })


@login_required(login_url='login')
def settings_premium(request):
    from .models import VipUser
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    return render(request, 'boshqaruv/premium_settings.html', {
        'vip_data':       vip_data,
        'active_section': 'premium',
    })


@login_required(login_url='login')
def settings_devices(request):
    from .models import ActiveSession
    sessions = ActiveSession.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'boshqaruv/devices.html', {
        'sessions':       sessions,
        'active_section': 'devices',
    })


@login_required(login_url='login')
def settings_privacy(request):
    return render(request, 'boshqaruv/privacy.html', {
        'active_section': 'privacy',
    })




def parse_user_agent(ua_string):
    """User-Agent stringidan browser va OS ni ajratib olish"""
    if not ua_string:
        return 'Noma\'lum', 'Noma\'lum', 'unknown'

    ua = ua_string.lower()

    # Browser aniqlash
    if 'edg/' in ua or 'edge/' in ua:
        browser = 'Microsoft Edge'
    elif 'opr/' in ua or 'opera' in ua:
        browser = 'Opera'
    elif 'chrome/' in ua and 'safari/' in ua:
        browser = 'Google Chrome'
    elif 'firefox/' in ua:
        browser = 'Mozilla Firefox'
    elif 'safari/' in ua and 'chrome/' not in ua:
        browser = 'Safari'
    elif 'samsungbrowser' in ua:
        browser = 'Samsung Browser'
    elif 'miuibrowser' in ua:
        browser = 'MIUI Browser'
    else:
        browser = 'Boshqa brauzer'

    # OS aniqlash
    if 'windows nt 10' in ua:
        os_name = 'Windows 10/11'
    elif 'windows nt 6.3' in ua:
        os_name = 'Windows 8.1'
    elif 'windows nt 6.1' in ua:
        os_name = 'Windows 7'
    elif 'windows' in ua:
        os_name = 'Windows'
    elif 'android' in ua:
        match = re.search(r'android\s([\d.]+)', ua)
        version = match.group(1) if match else ''
        os_name = f'Android {version}'.strip()
    elif 'iphone os' in ua or 'iphone' in ua:
        match = re.search(r'os\s([\d_]+)', ua)
        version = match.group(1).replace('_', '.') if match else ''
        os_name = f'iOS {version}'.strip()
    elif 'ipad' in ua:
        os_name = 'iPadOS'
    elif 'mac os x' in ua:
        os_name = 'macOS'
    elif 'linux' in ua:
        os_name = 'Linux'
    else:
        os_name = 'Noma\'lum OS'

    # Qurilma turi
    if any(x in ua for x in ['iphone', 'android', 'mobile', 'blackberry', 'windows phone']):
        device_type = 'mobile'
    elif any(x in ua for x in ['ipad', 'tablet']):
        device_type = 'tablet'
    elif any(x in ua for x in ['windows', 'macintosh', 'linux', 'x11']):
        device_type = 'desktop'
    else:
        device_type = 'unknown'

    return browser, os_name, device_type


def get_client_ip(request):
    x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded:
        return x_forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '0.0.0.0')


@login_required(login_url='login')
def settings_devices(request):
    from .models import ActiveSession
    from django.contrib.sessions.models import Session

    # Joriy sessionni ro'yxatga olish / yangilash
    session_key = request.session.session_key
    if not session_key:
        request.session.create()
        session_key = request.session.session_key

    ua_string  = request.META.get('HTTP_USER_AGENT', '')
    ip         = get_client_ip(request)
    browser, os_name, device_type = parse_user_agent(ua_string)
    device_name = f"{browser} / {os_name}"

    ActiveSession.objects.update_or_create(
        session_key=session_key,
        defaults={
            'user':        request.user,
            'ip_address':  ip,
            'user_agent':  ua_string,
            'browser':     browser,
            'os_name':     os_name,
            'device_type': device_type,
            'device_name': device_name,
        }
    )

    # Foydalanuvchining barcha sessionlari
    sessions = ActiveSession.objects.filter(user=request.user).order_by('-last_activity')

    if request.method == 'POST':
        action = request.POST.get('action')
        target_key = request.POST.get('session_key')

        if action == 'logout_single' and target_key:
            # Tanlangan qurilmani chiqarish
            if target_key != session_key:  # O'zini chiqarmasin
                try:
                    Session.objects.filter(session_key=target_key).delete()
                except Exception:
                    pass
                ActiveSession.objects.filter(
                    session_key=target_key,
                    user=request.user
                ).delete()

        elif action == 'logout_all':
            # Joriy qurilmadan tashqari hammasini chiqarish
            other_sessions = ActiveSession.objects.filter(
                user=request.user
            ).exclude(session_key=session_key)
            for s in other_sessions:
                try:
                    Session.objects.filter(session_key=s.session_key).delete()
                except Exception:
                    pass
            other_sessions.delete()

        return redirect('settings_devices')

    return render(request, 'boshqaruv/devices.html', {
        'sessions':          sessions,
        'current_session':   session_key,
        'active_section':    'devices',
    })

def anime_category(request):
    from .models import AnimeSectionItem

    # BARCHA ANIME — hamma card chiqadi
    all_movies = Movie.objects.select_related('category').prefetch_related('episodes').order_by('-created_at')

    # KUNLIK ANIME — faqat admin "daily" sifatida qo'shgan animelar
    daily_movies = Movie.objects.select_related('category').prefetch_related('episodes').filter(
        section_items__section='daily'
    ).order_by('section_items__order', '-section_items__created_at')

    # ANIME FILM — faqat admin "film" sifatida qo'shgan animelar
    movie_films = Movie.objects.select_related('category').prefetch_related('episodes').filter(
        section_items__section='film'
    ).order_by('section_items__order', '-section_items__created_at')

    context = {
        'daily_movies': daily_movies,
        'all_movies': all_movies,
        'movie_films': movie_films,
    }
    return render(request, 'category.html', context)


@login_required
def notice(request):
    # Admin tomonidan yangi ommaviy xabar yuborish
    if request.method == "POST" and (request.user.is_staff or request.user.is_superuser):
        title = request.POST.get('title', '').strip()
        message = request.POST.get('message', '').strip()
        send_push = request.POST.get('send_push') == '1' or 'send_push' in request.POST

        if message:
            new_notice = Notice.objects.create(
                notice_type='admin',
                title=title or "BESTMEDIA E'lon",
                message=message,
                created_by=request.user,
                is_active=True
            )
            if send_push:
                send_broadcast_push_notification(
                    title=new_notice.title,
                    body=message[:150],
                    url='/notice/'
                )
            messages.success(request, "Ommaviy e'lon va Push bildirishnoma barcha qurilmalarga yuborildi!")
        else:
            messages.error(request, "Xabar matni bo'sh bo'lishi mumkin emas!")
        return redirect('notice')

    base_qs = Notice.objects.filter(is_active=True).filter(
        Q(notice_type='admin', target_user__isnull=True) |
        Q(notice_type='reply', target_user=request.user)
    )

    # Barchasini o'qilgan qilish
    if request.GET.get('mark_all') == '1':
        unread_ids = base_qs.exclude(reads__user=request.user).values_list('id', flat=True)
        NoticeRead.objects.bulk_create(
            [NoticeRead(user=request.user, notice_id=nid) for nid in unread_ids],
            ignore_conflicts=True
        )
        return redirect('notice')

    # Bitta cardga bosilganda — o'qilgan qilish
    read_id = request.GET.get('read')
    if read_id and read_id.isdigit():
        notice_obj = base_qs.filter(id=read_id).first()
        if notice_obj:
            NoticeRead.objects.get_or_create(user=request.user, notice=notice_obj)
            if notice_obj.notice_type == 'reply':
                if notice_obj.related_movie_comment_id:
                    comment = notice_obj.related_movie_comment
                    url = reverse('movie_detail', args=[comment.movie_id])
                    return redirect(f"{url}#comment-{comment.id}")
                return redirect('chat')  # chat javobi bo'lsa — chatga olib boradi
        return redirect('notice')  # admin xabari bo'lsa — shu sahifada qoladi

    read_ids = set(
        NoticeRead.objects.filter(user=request.user).values_list('notice_id', flat=True)
    )

    notices = list(
        base_qs.select_related('created_by', 'related_chat_message', 'related_movie_comment')
        .order_by('-created_at')
    )
    for n in notices:
        n.is_read = n.id in read_ids
        # Chat javobimi yoki Anime izohiga javobmi — belgilab qo'yamiz (ixtiyoriy, UI uchun)
        n.source = 'movie' if n.related_movie_comment_id else ('chat' if n.related_chat_message_id else None)

    # ===== IKKI BO'LIMGA AJRATISH =====
    admin_notices = [n for n in notices if n.notice_type == 'admin']
    reply_notices = [n for n in notices if n.notice_type == 'reply']

    admin_unread_count = sum(1 for n in admin_notices if not n.is_read)
    reply_unread_count = sum(1 for n in reply_notices if not n.is_read)

    return render(request, 'notice.html', {
        'admin_notices': admin_notices,
        'reply_notices': reply_notices,
        'admin_unread_count': admin_unread_count,
        'reply_unread_count': reply_unread_count,
    })

# =======================
# SERVICE WORKER / MANIFEST / OFFLINE
# =======================
def service_worker_view(request):
    content = render_to_string('service-worker.js')
    response = HttpResponse(content, content_type='application/javascript')
    # MUHIM: brauzer bu faylni keshlamasin — aks holda yangi versiya
    # chiqarganda foydalanuvchilarda eski SW ishlab qolaveradi
    response['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response['Service-Worker-Allowed'] = '/'
    return response


def manifest_view(request):
    content = render_to_string('manifest.json')
    return HttpResponse(content, content_type='application/manifest+json')


def offline_view(request):
    return render(request, 'offline.html')

def activate_vip_premium_perks(user):
    """
    VIP obuna sotib olinganda (balans yoki jackpot orqali) avtomatik:
    - 'Oxirgi versiyani sinab ko'rish' (beta home) yoqiladi
    - 'Premium fon' yoqiladi va admin yuklagan ENG OXIRGI fon o'rnatiladi
    """
    from .models import UserSettings, PremiumBackground
    settings_obj, _ = UserSettings.objects.get_or_create(user=user)

    settings_obj.beta_home_on = True
    settings_obj.beta_home_expire = timezone.now() + timedelta(days=BETA_HOME_TRIAL_DAYS)

    latest_bg = PremiumBackground.objects.order_by('-created_at').first()
    if latest_bg:
        settings_obj.premium_bg = latest_bg
        settings_obj.premium_bg_on = True

    settings_obj.save()


VIP_PLANS = [
    {'key': '1_5week', 'label': "1.5 haftalik", 'price': 5000, 'days': 11},
    {'key': '1_month', 'label': "1 oylik", 'price': 10000, 'days': 30},
    {'key': '3_month', 'label': "3 oylik", 'price': 28000, 'days': 90},
    {'key': '6_month', 'label': "6 oylik", 'price': 51000, 'days': 180},
]
VIP_PLANS_DICT = {p['key']: p for p in VIP_PLANS}

@login_required
def hisobim_page(request):
    from .models import UserBalance
    balance, _ = UserBalance.objects.get_or_create(user=request.user)
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)

    tz = ZoneInfo('Asia/Tashkent')
    history = AccountHistory.objects.filter(user=request.user).order_by('-created_at')[:50]
    for h in history:
        h.local_time = localtime(h.created_at, tz)

    my_debt_pending = DebtRequest.objects.filter(user=request.user, status='pending').exists()

    vip_expire_local = None
    if vip_data.vip_active():
        vip_expire_local = localtime(vip_data.vip_expire, tz)

    # YANGI — "Batafsil" oynasi uchun
    vip_thank_video = VipThankVideo.objects.filter(is_active=True).first()
    joined_local = localtime(request.user.date_joined, tz)
    user_level = request.user.get_level()

    return render(request, 'hisobim.html', {
        'balance': balance,
        'vip_data': vip_data,
        'vip_expire_local': vip_expire_local,
        'vip_plans': VIP_PLANS,
        'history': history,
        'my_debt_pending': my_debt_pending,
        'vip_thank_video': vip_thank_video,   # YANGI
        'joined_local': joined_local,         # YANGI
        'user_level': user_level,             # YANGI
    })


@login_required
def vip_buy_balance(request, plan_key):
    if request.method == 'POST':
        plan = VIP_PLANS_DICT.get(plan_key)
        if not plan:
            messages.error(request, "Noto'g'ri reja tanlandi.")
            return redirect('hisobim_page')

        balance, _ = UserBalance.objects.get_or_create(user=request.user)
        if balance.amount < plan['price']:
            messages.error(request, "Hisobingizda mablag' yetarli emas.")
            return redirect('hisobim_page')

        UserBalance.objects.filter(user=request.user).update(amount=F('amount') - plan['price'])

        vip_data, _ = VipUser.objects.get_or_create(user=request.user)
        now = timezone.now()
        base = vip_data.vip_expire if (vip_data.vip_expire and vip_data.vip_expire > now) else now
        vip_data.is_vip = True
        vip_data.tier = 'vip'
        vip_data.vip_expire = base + timedelta(days=plan['days'])
        vip_data.save()

        activate_vip_premium_perks(request.user)   # YANGI — beta home + premium fon avtomatik yoqiladi

        AccountHistory.objects.create(
            user=request.user,
            text=f"{plan['price']:,} so'm — {plan['label']} VIP obuna aktivlashtirildi".replace(',', '.')
        )
        messages.success(request, f"{plan['label']} VIP obuna faollashtirildi!")
    return redirect('hisobim_page')


@login_required
def debt_request_add(request):
    if request.method == 'POST':
        if DebtRequest.objects.filter(user=request.user, status='pending').exists():
            messages.warning(request, "Sizda hali ko'rib chiqilayotgan qarz so'rovi bor.")
        else:
            try:
                amount = int(request.POST.get('amount', 0))
            except ValueError:
                amount = 0
            if amount <= 0:
                messages.error(request, "To'g'ri summa kiriting.")
            else:
                DebtRequest.objects.create(user=request.user, amount=amount)
                AccountHistory.objects.create(
                    user=request.user,
                    text=f"{amount:,} so'm qarz so'raldi — ko'rib chiqilmoqda".replace(',', '.')
                )
                messages.success(request, "Qarz so'rovingiz yuborildi.")
    return redirect('hisobim_page')


@login_required
def balance_topup_add(request):
    if request.method == 'POST':
        try:
            amount = int(request.POST.get('amount', 0))
        except ValueError:
            amount = 0
        image = request.FILES.get('receipt_image')

        if amount <= 0 or not image:
            messages.error(request, "Summa va chek rasmini to'g'ri kiriting.")
        else:
            BalanceTopupRequest.objects.create(user=request.user, amount=amount, image=image)
            AccountHistory.objects.create(
                user=request.user,
                text=f"{amount:,} so'm hisobni to'ldirish so'rovi yuborildi — ko'rib chiqilmoqda".replace(',', '.')
            )
            messages.success(request, "So'rovingiz yuborildi! Admin tez orada tasdiqlaydi.")
    return redirect('hisobim_page')


@login_required
def jackpot_redeem(request):
    if request.method == 'POST':
        code_str = request.POST.get('code', '').strip()
        jackpot = JackpotCode.objects.filter(code__iexact=code_str).first() if code_str else None

        if not jackpot:
            messages.error(request, "Bunday jackpot kod topilmadi.")
        elif JackpotCodeUse.objects.filter(user=request.user, code=jackpot).exists():
            messages.error(request, "Siz bu koddan avval foydalangansiz.")
        elif not jackpot.is_valid():
            if jackpot.expires_at and jackpot.expires_at < timezone.now():
                reason = "muddati tugagan"
            elif jackpot.max_uses and jackpot.used_count() >= jackpot.max_uses:
                reason = "foydalanuvchilar soni to'lgan"
            else:
                reason = "faol emas"
            AccountHistory.objects.create(
                user=request.user,
                text=f"Jackpot: \"{jackpot.code}\" — ulgurmadingiz, {reason}"
            )
            messages.error(request, "Kod muddati tugagan, limitga yetgan yoki faol emas.")
        else:
            JackpotCodeUse.objects.create(user=request.user, code=jackpot)

            if jackpot.reward_type == 'vip_hour':
                vip_data, _ = VipUser.objects.get_or_create(user=request.user)
                now = timezone.now()
                base = vip_data.vip_expire if (vip_data.vip_expire and vip_data.vip_expire > now) else now
                vip_data.is_vip = True
                vip_data.tier = 'vip'
                vip_data.vip_expire = base + timedelta(hours=jackpot.vip_hours)
                vip_data.save()
                activate_vip_premium_perks(request.user)
                AccountHistory.objects.create(
                    user=request.user,
                    text=f"Jackpot: {jackpot.vip_hours} soatlik VIP obuna aktivlashtirildi 🎉"
                )
                messages.success(request, f"Tabriklaymiz! {jackpot.vip_hours} soatlik VIP obuna aktivlashtirildi.")

            elif jackpot.reward_type == 'vip_day':
                vip_data, _ = VipUser.objects.get_or_create(user=request.user)
                now = timezone.now()
                base = vip_data.vip_expire if (vip_data.vip_expire and vip_data.vip_expire > now) else now
                vip_data.is_vip = True
                vip_data.tier = 'vip'
                vip_data.vip_expire = base + timedelta(days=jackpot.vip_days)
                vip_data.save()
                activate_vip_premium_perks(request.user)
                AccountHistory.objects.create(
                    user=request.user,
                    text=f"Jackpot: {jackpot.vip_days} kunlik VIP obuna aktivlashtirildi 🎉"
                )
                messages.success(request, f"Tabriklaymiz! {jackpot.vip_days} kunlik VIP obuna aktivlashtirildi.")

            else:  # balance
                UserBalance.objects.filter(user=request.user).update(amount=F('amount') + jackpot.balance_amount)
                AccountHistory.objects.create(
                    user=request.user,
                    text=f"Jackpot: hisobingizga {jackpot.balance_amount:,} so'm tushdi 🎉".replace(',', '.')
                )
                messages.success(request, f"Tabriklaymiz! Hisobingizga {jackpot.balance_amount:,} so'm tushdi.".replace(',', '.'))
    return redirect('hisobim_page')


@login_required
def imkon_page(request):
    from .models import (
        UserSettings, PremiumBackground, AnimeVoteRequest, AnimeVote,
        AnimeRequestSuggestion, VipUser, PremiumMusic, VipThankVideo
    )
    musics = PremiumMusic.objects.filter(is_active=True)
    vip_videos = VipThankVideo.objects.filter(is_active=True).order_by('-created_at')
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    tier = vip_data.get_tier()
    is_premium = tier in ['premium', 'vip'] or request.user.is_staff or request.user.is_admin_user

    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    backgrounds = PremiumBackground.objects.all()

    vote_requests = (
        AnimeVoteRequest.objects
        .annotate(votes_count=models.Count('votes'))
        .order_by('-votes_count', '-created_at')
    )
    voted_ids = set(
        AnimeVote.objects.filter(user=request.user).values_list('request_id', flat=True)
    )

    premium_count = VipUser.objects.filter(is_vip=True).count()

    my_vote_request = AnimeVoteRequest.objects.filter(created_by=request.user).first()
    my_request = AnimeRequestSuggestion.objects.filter(user=request.user).first()

    requested_names = (
        AnimeRequestSuggestion.objects
        .values('name')
        .annotate(total=models.Count('id'))
        .order_by('-total')
    )

    # YANGI — BETA HOME (oxirgi versiyani sinab ko'rish) holati
    beta_home_active = False
    beta_expire_local = None
    if settings_obj.beta_home_on:
        if settings_obj.beta_home_expire and settings_obj.beta_home_expire > timezone.now():
            beta_home_active = True
            beta_expire_local = localtime(settings_obj.beta_home_expire, ZoneInfo('Asia/Tashkent'))
        else:
            settings_obj.beta_home_on = False
            settings_obj.save(update_fields=['beta_home_on'])

    profile_bg_groups = []
    for key, label in PROFILE_BG_LABELS:
        profile_bg_groups.append({
            'key': key,
            'label': label,
            'images': [{'idx': i, 'url': u} for i, u in enumerate(PROFILE_BG_IMAGES[key])],
        })
    profile_menu_images = PROFILE_MENU_IMAGES

    context = {
        'is_premium': is_premium,
        'user_tier': tier,
        'settings': settings_obj,
        'backgrounds': backgrounds,
        'vote_requests': vote_requests,
        'voted_ids': voted_ids,
        'premium_count': premium_count,
        'my_vote_request': my_vote_request,
        'my_request': my_request,
        'requested_names': requested_names,
        'beta_home_active': beta_home_active,      # YANGI
        'beta_expire_local': beta_expire_local,    # YANGI
        'musics': musics,
        'vip_videos': vip_videos,
        'profile_bg_groups': profile_bg_groups,
        'profile_menu_images': profile_menu_images,
    }
    return render(request, 'imkon.html', context)

@login_required
def imkon_toggle_profile_design(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    if not _is_premium_user(request.user):
        return JsonResponse({'error': 'Faqat premium/VIP azolar uchun'}, status=403)
    s, _ = UserSettings.objects.get_or_create(user=request.user)
    s.premium_profile_on = not s.premium_profile_on
    s.save()
    return JsonResponse({'premium_profile_on': s.premium_profile_on})


@login_required
def imkon_select_profile_bg(request, cat, idx):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    if not _is_premium_user(request.user):
        return JsonResponse({'error': 'Faqat premium/VIP azolar uchun'}, status=403)
    imgs = PROFILE_BG_IMAGES.get(cat)
    if imgs is None or idx < 0 or idx >= len(imgs):
        return JsonResponse({'error': "Noto'g'ri rasm"}, status=400)
    s, _ = UserSettings.objects.get_or_create(user=request.user)
    s.premium_profile_cat = cat
    s.premium_profile_bg_idx = idx
    s.save()
    return JsonResponse({'ok': True, 'cat': cat, 'idx': idx})


@login_required
def imkon_toggle_profile_menu(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    if not _is_premium_user(request.user):
        return JsonResponse({'error': 'Faqat premium/VIP azolar uchun'}, status=403)
    s, _ = UserSettings.objects.get_or_create(user=request.user)
    s.premium_profile_menu_on = not s.premium_profile_menu_on
    s.save()
    return JsonResponse({'premium_profile_menu_on': s.premium_profile_menu_on})

# =======================
# PREMIUM MUZIKA — YOQISH/O'CHIRISH
# =======================
@login_required
def imkon_toggle_music(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import VipUser
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    if vip_data.get_tier() not in ['premium', 'vip'] and not (request.user.is_staff or request.user.is_admin_user):
        return JsonResponse({'error': 'Faqat premium/VIP azolar uchun'}, status=403)

    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    settings_obj.premium_music_on = not settings_obj.premium_music_on
    settings_obj.save()

    return JsonResponse({'premium_music_on': settings_obj.premium_music_on})


# =======================
# PREMIUM MUZIKA — TANLASH (bosilgan musiqa saytda ijro bo'ladi)
# =======================
@login_required
def imkon_select_music(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import PremiumMusic, VipUser
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    if vip_data.get_tier() not in ['premium', 'vip'] and not (request.user.is_staff or request.user.is_admin_user):
        return JsonResponse({'error': 'Faqat premium/VIP azolar uchun'}, status=403)

    music = get_object_or_404(PremiumMusic, pk=pk, is_active=True)
    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    settings_obj.premium_music = music
    settings_obj.premium_music_on = True
    settings_obj.save()

    return JsonResponse({
        'ok': True,
        'music_id': music.id,
        'music_url': music.file.url,
        'music_name': music.name,
    })


# =======================
# PREMIUM MUZIKA — BALANDLIKNI SAQLASH
# (Faqat balandlik boshqariladi, daqiqa/pozitsiya boshqarilmaydi)
# =======================
@login_required
def imkon_set_music_volume(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    try:
        volume = int(request.POST.get('volume', 30))
    except ValueError:
        volume = 30
    volume = max(0, min(100, volume))

    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    settings_obj.premium_music_volume = volume
    settings_obj.save(update_fields=['premium_music_volume'])

    return JsonResponse({'ok': True, 'volume': volume})

@login_required
def imkon_toggle_beta_home(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import UserSettings, VipUser
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    if vip_data.get_tier() not in ['premium', 'vip'] and not (request.user.is_staff or request.user.is_admin_user):
        return JsonResponse({'error': 'Faqat premium/VIP azolar uchun'}, status=403)

    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    settings_obj.beta_home_on = not settings_obj.beta_home_on

    if settings_obj.beta_home_on:
        settings_obj.beta_home_expire = timezone.now() + timedelta(days=BETA_HOME_TRIAL_DAYS)
    settings_obj.save()

    expire_text = None
    if settings_obj.beta_home_on and settings_obj.beta_home_expire:
        expire_text = localtime(
            settings_obj.beta_home_expire, ZoneInfo('Asia/Tashkent')
        ).strftime('%d.%m.%Y %H:%M')

    return JsonResponse({
        'beta_home_on': settings_obj.beta_home_on,
        'expire_text': expire_text,
    })

@login_required
def imkon_toggle_bg(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import UserSettings, VipUser
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    if vip_data.get_tier() not in ['premium', 'vip'] and not (request.user.is_staff or request.user.is_admin_user):
        return JsonResponse({'error': 'Faqat premium/VIP azolar uchun'}, status=403)

    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    settings_obj.premium_bg_on = not settings_obj.premium_bg_on
    settings_obj.save()
    return JsonResponse({'premium_bg_on': settings_obj.premium_bg_on})


@login_required
def imkon_select_bg(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import UserSettings, PremiumBackground
    bg = get_object_or_404(PremiumBackground, pk=pk)
    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    settings_obj.premium_bg = bg
    settings_obj.premium_bg_on = True
    settings_obj.save()
    return JsonResponse({'ok': True, 'bg_id': bg.id, 'bg_url': bg.image.url})


@login_required
def imkon_toggle_telegram_download(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import UserSettings
    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    settings_obj.telegram_download_on = not settings_obj.telegram_download_on
    settings_obj.save()
    return JsonResponse({'telegram_download_on': settings_obj.telegram_download_on})

@login_required
def imkon_toggle_vip_box(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import UserSettings, VipUser
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    if vip_data.get_tier() not in ['premium', 'vip'] and not (request.user.is_staff or request.user.is_admin_user):
        return JsonResponse({'error': 'Faqat premium/VIP azolar uchun'}, status=403)

    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    settings_obj.premium_vip_box_on = not settings_obj.premium_vip_box_on
    settings_obj.save()
    return JsonResponse({'premium_vip_box_on': settings_obj.premium_vip_box_on})


@login_required
def imkon_toggle_vip_box_recent(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import UserSettings
    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    settings_obj.vip_box_show_recent_anime = not settings_obj.vip_box_show_recent_anime
    settings_obj.save()
    return JsonResponse({'vip_box_show_recent_anime': settings_obj.vip_box_show_recent_anime})


@login_required
def imkon_toggle_vip_box_expire(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import UserSettings
    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    settings_obj.vip_box_show_vip_expire = not settings_obj.vip_box_show_vip_expire
    settings_obj.save()
    return JsonResponse({'vip_box_show_vip_expire': settings_obj.vip_box_show_vip_expire})


@login_required
def imkon_select_vip_box_video(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import VipUser, VipThankVideo, UserSettings
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    if vip_data.get_tier() not in ['premium', 'vip'] and not (request.user.is_staff or request.user.is_admin_user):
        return JsonResponse({'error': 'Faqat premium/VIP azolar uchun'}, status=403)

    video_obj = get_object_or_404(VipThankVideo, pk=pk, is_active=True)
    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    settings_obj.vip_box_video = video_obj
    settings_obj.save()

    return JsonResponse({
        'ok': True,
        'video_id': video_obj.id,
        'video_url': video_obj.video.url if video_obj.video else '',
    })


@login_required
def imkon_vote_request_add(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import VipUser, AnimeVoteRequest
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    if vip_data.get_tier() not in ['premium', 'vip']:
        return JsonResponse({'error': "Faqat VIP azolar anime taklif qila oladi"}, status=403)

    if AnimeVoteRequest.objects.filter(created_by=request.user).exists():
        return JsonResponse({'error': "Siz allaqachon 1 ta anime taklif qilgansiz"}, status=400)

    name = request.POST.get('name', '').strip()
    if not name:
        return JsonResponse({'error': "Anime nomini kiriting"}, status=400)

    req = AnimeVoteRequest.objects.create(name=name, created_by=request.user)
    return JsonResponse({'ok': True, 'id': req.id, 'name': req.name})


@login_required
def imkon_vote(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import VipUser, AnimeVoteRequest, AnimeVote
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    if vip_data.get_tier() not in ['premium', 'vip']:
        return JsonResponse({'need_vip': True, 'error': "Ovoz berish uchun Premium/VIP obuna kerak"}, status=403)

    req = get_object_or_404(AnimeVoteRequest, pk=pk)
    vote, created = AnimeVote.objects.get_or_create(request=req, user=request.user)
    if not created:
        vote.delete()
        voted = False
    else:
        voted = True

    return JsonResponse({
        'voted': voted,
        'total_votes': req.total_votes(),
        'approved': req.total_votes() >= 10,
    })


@login_required
def imkon_anime_request_add(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    from .models import VipUser, AnimeRequestSuggestion
    vip_data, _ = VipUser.objects.get_or_create(user=request.user)
    if vip_data.get_tier() not in ['premium', 'vip']:
        return JsonResponse({'error': 'Faqat premium/VIP azolar uchun'}, status=403)

    if AnimeRequestSuggestion.objects.filter(user=request.user).exists():
        return JsonResponse({'error': "Siz allaqachon so'rov yuborgansiz"}, status=400)

    name = request.POST.get('name', '').strip()
    if not name:
        return JsonResponse({'error': "Anime nomini kiriting"}, status=400)

    AnimeRequestSuggestion.objects.create(user=request.user, name=name)
    return JsonResponse({'ok': True, 'name': name})

@login_required
def statistika_page(request):
    from .models import Poll, PollVote, WatchedEpisode, WatchHistory

    # ================= SO'ROVNOMALAR =================
    polls_qs = (
        Poll.objects.filter(is_active=True)
        .prefetch_related('options__votes')
        .order_by('-created_at')
    )

    user_votes = {}
    voted_options = PollVote.objects.filter(
        user=request.user, option__poll__in=polls_qs
    ).select_related('option')
    for v in voted_options:
        user_votes.setdefault(v.option.poll_id, set()).add(v.option_id)

    polls = []
    for poll in polls_qs:
        options = list(poll.options.all())
        total = sum(o.votes_count() for o in options)
        opts_data = []
        for o in options:
            count = o.votes_count()
            percent = round((count / total) * 100) if total else 0
            opts_data.append({
                'id': o.id,
                'text': o.text,
                'count': count,
                'percent': percent,
                'checked': o.id in user_votes.get(poll.id, set()),
            })
        polls.append({
            'id': poll.id,
            'question': poll.question,
            'subtitle': poll.subtitle,
            'multiple_choice': poll.multiple_choice,
            'options': opts_data,
            'voted': poll.id in user_votes,
            'total_votes': total,
        })

    # ================= KO'RILGAN HAJM STATISTIKASI =================
    watched_map = {}

    # 1) Qismli animelar — WatchedEpisode orqali (bir nechta qism = jamlanadi)
    ep_watches = (
        WatchedEpisode.objects
        .filter(user=request.user, episode__isnull=False)
        .select_related('movie', 'episode')
        .order_by('movie_id', 'episode__episode_number')
    )
    for w in ep_watches:
        m = w.movie
        entry = watched_map.setdefault(m.id, {
            'movie': m,
            'episode_numbers': [],
            'total_mb': 0.0,
        })
        entry['episode_numbers'].append(w.episode.episode_number)
        entry['total_mb'] += w.episode.get_size_mb() or 0

    # 2) Qismsiz filmlar — WatchHistory orqali (episode'lari yo'q animelar)
    history_no_ep = (
        WatchHistory.objects
        .filter(user=request.user, movie__episodes__isnull=True)
        .select_related('movie')
    )
    for h in history_no_ep:
        m = h.movie
        if m.id in watched_map:
            continue
        watched_map[m.id] = {
            'movie': m,
            'episode_numbers': [],
            'total_mb': m.get_size_mb() or 0,
        }

    watched_stats = []
    for data in watched_map.values():
        data['episode_numbers'].sort()
        data['total_mb_display'] = f"{data['total_mb']:.2f}"
        watched_stats.append(data)
    watched_stats.sort(key=lambda d: -d['total_mb'])

    return render(request, 'statistika.html', {
        'polls': polls,
        'watched_stats': watched_stats,
    })

@login_required
def poll_vote(request, poll_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)

    from .models import Poll, PollOption, PollVote

    poll = get_object_or_404(Poll, id=poll_id, is_active=True)
    option_ids = request.POST.getlist('option_ids[]') or request.POST.getlist('option_ids')

    if not option_ids:
        return JsonResponse({'error': "Kamida bitta variant tanlang"}, status=400)

    if not poll.multiple_choice:
        option_ids = option_ids[:1]

    valid_options = PollOption.objects.filter(poll=poll, id__in=option_ids)
    if not valid_options.exists():
        return JsonResponse({'error': "Noto'g'ri variant"}, status=400)

    # Eski ovozlarini o'chirib, yangisini yozamiz (qayta ovoz berish = yangilash)
    PollVote.objects.filter(user=request.user, option__poll=poll).delete()
    PollVote.objects.bulk_create([
        PollVote(user=request.user, option=opt) for opt in valid_options
    ])

    options = poll.options.all()
    total = sum(o.votes_count() for o in options)
    opts_data = [{
        'id': o.id,
        'text': o.text,
        'count': o.votes_count(),
        'percent': round((o.votes_count() / total) * 100) if total else 0,
        'checked': o.id in option_ids or str(o.id) in option_ids,
    } for o in options]

    return JsonResponse({'ok': True, 'options': opts_data, 'total_votes': total})

@login_required(login_url='login')
def telegram_connect(request):
    from .models import UserSettings
    settings_obj, _ = UserSettings.objects.get_or_create(user=request.user)
    return render(request, 'telegram.html', {
        'username': request.user.username,
        'settings': settings_obj,
    })


@login_required
def mark_episode_watched(request, episode_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)

    from .models import MovieEpisode, WatchedEpisode, WatchHistory
    episode = get_object_or_404(MovieEpisode, id=episode_id)

    WatchedEpisode.objects.get_or_create(
        user=request.user, movie=episode.movie, episode=episode
    )
    WatchHistory.objects.update_or_create(
        user=request.user, movie=episode.movie,
        defaults={'last_watched': timezone.now(), 'last_episode': episode}
    )
    return JsonResponse({'ok': True})





@login_required(login_url='login')
def daraja_oshirish_page(request):
    from django.db.models import Sum
    data, _ = daraja_kutarish.objects.get_or_create(user=request.user)
    bst = min(data.level, BST_MAX)

    # --- bosqich (ranglar kesimi) ---
    cur_idx = 0 if bst <= 10 else min((bst - 1) // 10, 5)
    stages = [
        {'range': r, 'name': n, 'color': c, 'active': i == cur_idx}
        for i, (r, n, c) in enumerate(BST_STAGES)
    ]
    stops = []
    for i, (_, _, color) in enumerate(BST_STAGES):
        a = BST_BOUNDS[i] / BST_MAX * 100
        b = BST_BOUNDS[i + 1] / BST_MAX * 100
        stops.append(f"{color} {a:.2f}%")
        stops.append(f"{color} {b:.2f}%")
    gradient = "linear-gradient(90deg, " + ", ".join(stops) + ")"

    ticks = [f"{v / BST_MAX * 100:.2f}" for v in BST_BOUNDS[1:-1]]
    scale = []
    for v in BST_BOUNDS:
        tx = "0%" if v == 0 else ("-100%" if v == BST_MAX else "-50%")
        scale.append({'v': v, 'left': f"{v / BST_MAX * 100:.2f}", 'tx': tx})

    # --- olingan BST lar ---
    earned = {
        r['source']: r['t'] for r in
        BstLog.objects.filter(user=request.user).values('source').annotate(t=Sum('amount'))
    }
    chat_today = BstLog.objects.filter(
        user=request.user, source='chat_daily', ref=_tz_today()
    ).exists()

    # --- puzzle ---
    nxt = _puzzle_next_time(data)
    puzzle_wait = int((nxt - timezone.now()).total_seconds()) if nxt else 0

    context = {
        'bst': bst, 'bst_max': BST_MAX, 'goal': BST_PREMIUM_GOAL,
        'percent_css': f"{bst / BST_MAX * 100:.2f}",
        'cur_color': BST_STAGES[cur_idx][2],
        'cur_stage_name': BST_STAGES[cur_idx][1],
        'gradient': gradient, 'ticks': ticks, 'scale': scale, 'stages': stages,

        'reward_claimed': data.reward_claimed,
        'can_claim': (not data.reward_claimed) and bst >= BST_PREMIUM_GOAL,
        'goal_left': max(BST_PREMIUM_GOAL - bst, 0),

        'puzzle_image': PUZZLE_IMAGE_URL,
        'puzzle_reward': PUZZLE_REWARD_BST,
        'puzzle_available': nxt is None,
        'puzzle_wait': puzzle_wait,

        'earned_reels': earned.get('reel_like', 0) + earned.get('reel_comment', 0),
        'earned_news': earned.get('news_like', 0),
        'earned_movie': earned.get('movie_comment', 0),
        'chat_today': chat_today,

        'url_reels': _safe_url(['reelbest_page'], '/reels/'),
        'url_chat': _safe_url(['chat'], '/chat/'),
        'url_news': _safe_url(['news_feed', 'news'], '/news/'),
        'url_anime': _safe_url(['anime_category'], '/'),
    }
    return render(request, 'daraja_oshirish.html', context)


@login_required
def daraja_claim_reward(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    with transaction.atomic():
        data, _ = daraja_kutarish.objects.select_for_update().get_or_create(user=request.user)
        if data.reward_claimed:
            return JsonResponse({'error': "Yutuq allaqachon olingan"}, status=400)
        if data.level < BST_PREMIUM_GOAL:
            return JsonResponse({'error': f"Yutuq uchun {BST_PREMIUM_GOAL} BST kerak"}, status=400)

        data.reward_claimed = True
        data.save()

        vip_data, _ = VipUser.objects.get_or_create(user=request.user)
        if vip_data.vip_active():
            vip_data.vip_expire = vip_data.vip_expire + timedelta(days=1)   # tarifni pasaytirmaymiz
        else:
            vip_data.is_vip = True
            vip_data.tier = 'premium'
            vip_data.vip_expire = timezone.now() + timedelta(days=1)
        vip_data.save()

        AccountHistory.objects.create(
            user=request.user,
            text=f"{BST_PREMIUM_GOAL} BST yutug'i: 1 kunlik Premium aktivlashtirildi 🎉"
        )
    return JsonResponse({'ok': True})


def _new_puzzle_cells():
    cells = list(range(9))
    while cells == list(range(9)):
        random.shuffle(cells)
    return cells


@login_required
def daraja_puzzle_start(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    with transaction.atomic():
        data, _ = daraja_kutarish.objects.select_for_update().get_or_create(user=request.user)
        if _puzzle_next_time(data):
            return JsonResponse({'error': "Puzzle bugun yechilgan. 24 soatdan keyin urinib ko'ring"}, status=400)

        if data.puzzle_cells:
            cells = [int(x) for x in data.puzzle_cells.split(',')]
        else:
            cells = _new_puzzle_cells()
            data.puzzle_cells = ','.join(map(str, cells))
        data.puzzle_started_at = timezone.now()   # vaqt har startda qayta boshlanadi
        data.save()
    return JsonResponse({'ok': True, 'cells': cells})


@login_required
def daraja_puzzle_finish(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST talab qilinadi'}, status=405)
    try:
        moves = json.loads(request.body).get('moves')
        assert isinstance(moves, list) and len(moves) <= 300
        moves = [(int(a), int(b)) for a, b in moves]
        assert all(0 <= a <= 8 and 0 <= b <= 8 and a != b for a, b in moves)
    except Exception:
        return JsonResponse({'error': "Noto'g'ri ma'lumot"}, status=400)

    with transaction.atomic():
        data, _ = daraja_kutarish.objects.select_for_update().get_or_create(user=request.user)
        if _puzzle_next_time(data):
            return JsonResponse({'error': "Puzzle bugun yechilgan"}, status=400)
        if not data.puzzle_cells or not data.puzzle_started_at:
            return JsonResponse({'error': "Puzzle boshlanmagan"}, status=400)

        cells = [int(x) for x in data.puzzle_cells.split(',')]
        for a, b in moves:
            cells[a], cells[b] = cells[b], cells[a]
        if cells != list(range(9)):
            return JsonResponse({'error': "Puzzle to'g'ri terilmagan"}, status=400)

        elapsed = (timezone.now() - data.puzzle_started_at).total_seconds()
        if elapsed < PUZZLE_MIN_SECONDS:
            return JsonResponse({'error': "Juda tez! Qaytadan urinib ko'ring"}, status=400)

        now = timezone.now()
        gained = min(PUZZLE_REWARD_BST, BST_MAX - data.level)
        data.level += gained
        data.puzzle_last_done = now
        data.puzzle_cells = ''
        data.puzzle_started_at = None
        data.save()
        if gained:
            BstLog.objects.create(user=request.user, source='puzzle',
                                  ref=now.isoformat(), amount=gained)
    return JsonResponse({'ok': True, 'gained': gained, 'level': data.level})












def _pin_host_ok(url):
    """Faqat Pinterest domenlari (SSRF dan himoya)"""
    try:
        p = urlparse(url)
    except ValueError:
        return False
    if p.scheme not in ('http', 'https') or not p.hostname:
        return False
    h = p.hostname.lower()
    return any(h == d or h.endswith('.' + d) for d in PIN_DOMAINS)


def _extract_pin_image(url):
    """pin.it / pinterest.com havoladan rasm URL ni oladi. Topilmasa None."""
    url = (url or '').strip()
    if not _pin_host_ok(url):
        return None

    host = urlparse(url).hostname.lower()
    if host == 'pinimg.com' or host.endswith('.pinimg.com'):
        return url

    html = None
    cur = url
    try:
        for _ in range(5):
            r = requests.get(
                cur, headers={'User-Agent': PIN_UA, 'Accept-Language': 'en'},
                timeout=8, allow_redirects=False, stream=True
            )
            if r.status_code in (301, 302, 303, 307, 308):
                nxt = urljoin(cur, r.headers.get('Location', ''))
                r.close()
                if not _pin_host_ok(nxt):
                    return None
                cur = nxt
                continue
            if r.status_code != 200:
                r.close()
                return None
            html = r.raw.read(600000, decode_content=True).decode('utf-8', 'ignore')
            r.close()
            break
    except requests.RequestException:
        return None

    if not html:
        return None

    m = (re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
         or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', html, re.I))
    if not m:
        return None

    img = m.group(1).replace('&amp;', '&')
    if not _pin_host_ok(img):
        return None
    return img.replace('/236x/', '/736x/').replace('/474x/', '/736x/')


def _pp_approved(user):
    return ProfileVerification.objects.filter(user=user, status='approved').exists()


def _pp_bad(msg, status=400):
    return JsonResponse({'ok': False, 'error': msg}, status=status)


def _card_to_dict(c):
    return {
        'id': c.id,
        'title': c.title,
        'image': c.image_url,
        'roles': [{'id': r.id, 'name': r.name, 'image': r.image_url} for r in c.roles.all()],
    }


def public_profile(request, username):
    target = (
        CustomUser.objects.select_related('avatar').filter(username=username).first()
        or CustomUser.objects.select_related('avatar').filter(username__iexact=username).first()
    )
    if not target:
        raise Http404("Foydalanuvchi topilmadi")

    tz = ZoneInfo('Asia/Tashkent')
    is_own = request.user.is_authenticated and request.user.id == target.id

    ver = ProfileVerification.objects.filter(user=target).first()
    approved = bool(ver and ver.status == 'approved')

    verify_state = None   # None | 'none' | 'pending' | 'rejected' | 'approved_msg'
    if is_own:
        if not ver:
            verify_state = 'none'
        elif ver.status in ('pending', 'rejected'):
            verify_state = ver.status
        elif ver.status == 'approved' and not ver.seen_by_user:
            verify_state = 'approved_msg'
            ver.seen_by_user = True
            ver.save(update_fields=['seen_by_user'])

    info = None
    info_rows = []
    cards_data = []
    bg_style = ''
    bg_colors = []

    if approved:
        info = PublicProfileInfo.objects.select_related('bg_color').filter(user=target).first()
        empty = "Kiritilmagan"
        g = lambda f: ((getattr(info, f, '') or '').strip() if info else '')

        info_rows = [
            {'label': 'I.FO', 'value': g('ifo') or empty, 'empty': not g('ifo')},
            {'label': 'Tahallusi', 'value': g('nickname') or empty, 'empty': not g('nickname')},
            {'label': 'Ishlagan fandubi', 'value': g('fandub') or empty, 'empty': not g('fandub')},
        ]
        if g('status_text'):
            info_rows.append({'label': 'Status', 'value': g('status_text'), 'empty': False})
        info_rows.append({'label': 'Shiori', 'value': g('motto') or empty, 'empty': not g('motto')})

        cards = target.pp_cards.prefetch_related('roles')
        cards_data = [_card_to_dict(c) for c in cards]

        if info and info.bg_image_url:
            bg_style = f"background-image:url('{info.bg_image_url}');"
        elif info and info.bg_color:
            bg_style = f"background:{info.bg_color.value};"

        if is_own:
            bg_colors = list(ProfileBgColor.objects.filter(is_active=True))

    return render(request, 'public_profile.html', {
        'target': target,
        'tier': target.active_tier(),
        'level': target.get_level(),
        'watched_count': target.watched_count(),
        'days_joined': target.days_since_joined(),
        'joined_local': localtime(target.date_joined, tz),
        'is_own': is_own,

        'ver': ver,
        'approved': approved,
        'verify_state': verify_state,
        'info': info,
        'info_rows': info_rows,
        'cards_data': cards_data,
        'bg_style': bg_style,
        'bg_colors': bg_colors,
    })


@login_required
def pp_verify_request(request):
    if request.method != 'POST':
        return redirect('public_profile', username=request.user.username)

    ver = ProfileVerification.objects.filter(user=request.user).first()
    if ver and ver.status in ('pending', 'approved'):
        return redirect('public_profile', username=request.user.username)

    if ver:
        ver.status = 'pending'
        ver.admin_note = ''
        ver.seen_by_user = False
        ver.processed_at = None
        ver.requested_at = timezone.now()
        ver.save()
    else:
        ProfileVerification.objects.create(user=request.user)

    messages.success(request, "So'rov yuborildi. Admin tasdiqlashini kuting.")
    return redirect('public_profile', username=request.user.username)


@login_required
def pp_info_save(request):
    if request.method != 'POST' or not _pp_approved(request.user):
        return redirect('public_profile', username=request.user.username)

    info, _ = PublicProfileInfo.objects.get_or_create(user=request.user)
    info.ifo = request.POST.get('ifo', '').strip()[:120]
    info.nickname = request.POST.get('nickname', '').strip()[:80]
    info.fandub = request.POST.get('fandub', '').strip()[:150]
    info.status_text = request.POST.get('status_text', '').strip()[:150]
    info.motto = request.POST.get('motto', '').strip()[:200]
    info.save()

    messages.success(request, "Ma'lumotlar saqlandi!")
    return redirect('public_profile', username=request.user.username)


@login_required
def pp_bg_set(request):
    if request.method != 'POST':
        return _pp_bad('POST talab qilinadi', 405)
    if not _pp_approved(request.user):
        return _pp_bad('Avval akkauntni tasdiqlating', 403)

    info, _ = PublicProfileInfo.objects.get_or_create(user=request.user)
    mode = request.POST.get('mode')

    if mode == 'image':
        link = request.POST.get('url', '').strip()
        img = _extract_pin_image(link)
        if not img:
            return _pp_bad("Havoladan rasm topilmadi. Pinterest havolasini tekshiring.")
        info.bg_image_url = img
        info.bg_source_url = link[:600]
        info.bg_color = None
    elif mode == 'color':
        color = ProfileBgColor.objects.filter(id=request.POST.get('color_id'), is_active=True).first()
        if not color:
            return _pp_bad("Rang topilmadi")
        info.bg_color = color
        info.bg_image_url = ''
        info.bg_source_url = ''
    elif mode == 'clear':
        info.bg_color = None
        info.bg_image_url = ''
        info.bg_source_url = ''
    else:
        return _pp_bad("Noto'g'ri amal")

    info.save()
    return JsonResponse({'ok': True})


@login_required
def pp_card_add(request):
    if request.method != 'POST':
        return _pp_bad('POST talab qilinadi', 405)
    if not _pp_approved(request.user):
        return _pp_bad('Avval akkauntni tasdiqlating', 403)

    title = request.POST.get('title', '').strip()[:100]
    link = request.POST.get('url', '').strip()
    if not title:
        return _pp_bad("Card nomini kiriting")

    img = _extract_pin_image(link)
    if not img:
        return _pp_bad("Havoladan rasm topilmadi. Pinterest havolasini tekshiring.")

    last = request.user.pp_cards.aggregate(m=Max('order'))['m'] or 0
    card = ProfileCard.objects.create(
        user=request.user, title=title, image_url=img,
        source_url=link[:600], order=last + 1
    )
    return JsonResponse({'ok': True, 'card': _card_to_dict(card)})


@login_required
def pp_card_delete(request, pk):
    if request.method != 'POST':
        return _pp_bad('POST talab qilinadi', 405)
    card = get_object_or_404(ProfileCard, pk=pk, user=request.user)
    card.delete()
    return JsonResponse({'ok': True})


@login_required
def pp_role_add(request, card_id):
    if request.method != 'POST':
        return _pp_bad('POST talab qilinadi', 405)
    if not _pp_approved(request.user):
        return _pp_bad('Avval akkauntni tasdiqlating', 403)

    card = get_object_or_404(ProfileCard, pk=card_id, user=request.user)
    name = request.POST.get('title', '').strip()[:100]
    link = request.POST.get('url', '').strip()
    if not name:
        return _pp_bad("Rol nomini kiriting")

    img = _extract_pin_image(link)
    if not img:
        return _pp_bad("Havoladan rasm topilmadi. Pinterest havolasini tekshiring.")

    role = ProfileRole.objects.create(card=card, name=name, image_url=img, source_url=link[:600])
    return JsonResponse({'ok': True, 'role': {'id': role.id, 'name': role.name, 'image': role.image_url}})


@login_required
def pp_role_delete(request, pk):
    if request.method != 'POST':
        return _pp_bad('POST talab qilinadi', 405)
    role = get_object_or_404(ProfileRole, pk=pk, card__user=request.user)
    role.delete()
    return JsonResponse({'ok': True})



def chibi_latest(request):
    movies = (Movie.objects
              .annotate(last_ep_at=Max('episodes__created_at'))
              .filter(last_ep_at__isnull=False)
              .order_by('-last_ep_at')[:3])
    data = []
    for m in movies:
        e = m.episodes.order_by('-episode_number').first()   # eng katta qism raqami
        if not e:
            continue
        data.append({
            "title": m.title,
            "episode": e.episode_number,
            "url": reverse('movie_detail', args=[m.id]) + f"?episode={e.id}",
            "created_at": m.last_ep_at.isoformat(),
            "poster": m.image.url if m.image else "",
        })
    return JsonResponse(data, safe=False)
