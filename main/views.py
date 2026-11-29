import uuid

from django.db import transaction
from django.db.models import F, Q
from django.http import Http404
from django.utils.http import url_has_allowed_host_and_scheme
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from django.contrib.auth.models import User, auth
from django.contrib import messages 
from .forms import PostForm
from .models import Profile, Post, LikePost, FollowersCount
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse 
from django.http import JsonResponse
import requests
from django.conf import settings as django_settings
# from django.urls import reverse

# from chat.models import Thread

# Create your views here.

FEED_FOR_YOU = 'for_you'
FEED_FOLLOWING = 'following'
FEED_LIMIT = 50
SEARCH_LIMIT = 30


def redirect_back(request, *default_args, **default_kwargs):
    """Redirect to a safe `next` URL from the submitted form, else to the default."""
    target = request.POST.get('next', '')
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(target)
    return redirect(*default_args, **default_kwargs)


@login_required
def index(request):
    user_profile = Profile.objects.select_related('user').get(user=request.user)
    active_feed = FEED_FOLLOWING if request.GET.get('feed') == FEED_FOLLOWING else FEED_FOR_YOU

    followed_ids = FollowersCount.objects.filter(follower=request.user).values('user_id')

    posts = Post.objects.select_related('user').order_by('-created_at')
    if active_feed == FEED_FOLLOWING:
        posts = posts.filter(Q(user_id__in=followed_ids) | Q(user=request.user))
    feed_list = list(posts[:FEED_LIMIT])

    author_ids = {post.user_id for post in feed_list}
    profile_images = {
        profile.user_id: profile.profileimg
        for profile in Profile.objects.filter(user_id__in=author_ids)
    }
    liked_ids = set(
        LikePost.objects.filter(user=request.user).values_list('post_id', flat=True)
    )
    for post in feed_list:
        post.profile_image = profile_images.get(post.user_id)
        post.liked = post.pk in liked_ids

    suggestions = list(
        Profile.objects.exclude(user_id__in=followed_ids)
        .exclude(user=request.user)
        .select_related('user')
        .order_by('?')[:4]
    )

    context = {
        'user_profile': user_profile,
        'posts': feed_list,
        'active_feed': active_feed,
        'suggestions_username_profile_list': suggestions,
    }
    return render(request, 'home.html', context)

@login_required
def upload(request):
    if request.method != 'POST':
        return redirect('/')

    form = PostForm(request.POST, {'image': request.FILES.get('image_upload')})
    if form.is_valid():
        post = form.save(commit=False)
        post.user = request.user
        post.save()
        messages.success(request, 'Post uploaded successfully!')
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return redirect('/')

@login_required
def search(request):
    query = request.GET.get('q', '').strip()
    results = []
    if query:
        results = list(
            Profile.objects.filter(user__username__icontains=query)
            .select_related('user')
            .order_by('user__username')[:SEARCH_LIMIT]
        )
    return render(request, 'search.html', {'query': query, 'results': results})

@login_required
@require_POST
def like_post(request):
    try:
        post_id = uuid.UUID(request.POST.get('post_id', ''))
    except ValueError:
        raise Http404('Invalid post id')

    post = get_object_or_404(Post, id=post_id)

    with transaction.atomic():
        like, created = LikePost.objects.get_or_create(post=post, user=request.user)
        if created:
            Post.objects.filter(pk=post.pk).update(num_of_likes=F('num_of_likes') + 1)
        else:
            like.delete()
            Post.objects.filter(pk=post.pk).update(num_of_likes=F('num_of_likes') - 1)

    return redirect_back(request, '/')

@login_required
def profile(request, pk):
    user_object = get_object_or_404(User, username=pk)
    user_profile = get_object_or_404(Profile, user=user_object)

    all_posts = Post.objects.filter(user=user_object)
    user_post_length = all_posts.count()
    user_posts = all_posts.exclude(image='').order_by('-created_at')

    is_following = FollowersCount.objects.filter(follower=request.user, user=user_object).exists()

    context = {
        'user_object': user_object,
        'user_profile': user_profile,
        'user_posts': user_posts,
        'user_post_length': user_post_length,
        'button_text': 'Unfollow' if is_following else 'Follow',
        'is_following': is_following,
        'is_own_profile': user_object == request.user,
        'user_followers': FollowersCount.objects.filter(user=user_object).count(),
        'user_following': FollowersCount.objects.filter(follower=user_object).count(),
        'other_user_id': user_profile.user.id,
    }
    return render(request, 'profile.html', context)

@login_required
def follow(request):
    if request.method != 'POST':
        return redirect('/')

    target = User.objects.filter(username=request.POST.get('user', '')).first()
    if target is None or target == request.user:
        return redirect('/')

    deleted, _ = FollowersCount.objects.filter(follower=request.user, user=target).delete()
    if not deleted:
        FollowersCount.objects.get_or_create(follower=request.user, user=target)
    return redirect_back(request, 'profile', pk=target.username)


@login_required
def settings(request):
    user_profile = Profile.objects.get(user=request.user)

    if request.method == 'POST':

        if request.FILES.get('image') == None:
            image = user_profile.profileimg
            bio = request.POST['bio']
            location = request.POST['location']

            user_profile.profileimg  = image
            user_profile.bio = bio
            user_profile.location = location
            user_profile.save()
        if request.FILES.get('image') != None:
            image = request.FILES.get('image')
            bio = request.POST['bio']
            location = request.POST['location']

            user_profile.profileimg  = image
            user_profile.bio = bio
            user_profile.location = location
            user_profile.save()
        return redirect('settings')

    return render(request, 'setting.html',{'user_profile': user_profile, 'is_settings_page': True   })

   

@login_required
def logout(request):
    auth.logout(request)
    return redirect('login_or_register')




def proxy_news(request):
    api_key = django_settings.NEWS_API_KEY
    if not api_key:
        return JsonResponse({'error': 'News API key is not configured'}, status=503)
    try:
        response = requests.get(
            'https://newsapi.org/v2/top-headlines',
            params={'sources': 'bbc-news', 'apiKey': api_key},
            timeout=5,
        )
        response.raise_for_status()
        return JsonResponse(response.json())
    except requests.RequestException:
        return JsonResponse({'error': 'News service unavailable'}, status=502)




@login_required
def Library(request):
    return render(request, 'Library.html')

@login_required
def Book(request):
    return render(request, 'book.html')




def login_or_register(request):
    if request.method == 'POST':
        if 'signup' in request.POST:
            # Signup Logic
            username = request.POST['username']
            email = request.POST['email']
            password = request.POST['password']
            password2 = request.POST['password2']
            
            if password == password2:
                if User.objects.filter(email=email).exists():
                    messages.info(request, 'Email Taken')
                    return redirect('login_or_register')
                elif User.objects.filter(username=username).exists():
                    messages.info(request, 'Username taken')
                    return redirect('login_or_register')
                else:
                    user = User.objects.create_user(username=username, email=email, password=password)
                    user.save()

                    # Log user in and direct to settings page
                    user_login = auth.authenticate(username=username, password=password)
                    auth.login(request, user_login)

                    return redirect('settings')
            else:
                messages.info(request, 'Passwords do not match!')
                return redirect('login_or_register')
        elif 'signin' in request.POST:
            # Signin Logic
            username = request.POST['username']
            password = request.POST['password']

            user = auth.authenticate(username=username, password=password)

            if user is not None:
                auth.login(request, user)
                return redirect('/')
            else:
                messages.info(request, 'Invalid credentials')
                return redirect('login_or_register')
    return render(request, 'LoginorRegister.html')


