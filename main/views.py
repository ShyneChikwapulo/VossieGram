import math
import uuid

from django.db import transaction
from django.db.models import F, Q
from django.http import Http404
from django.utils.http import url_has_allowed_host_and_scheme
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from django.contrib.auth.models import User, auth
from django.contrib import messages 
from django.contrib.auth.forms import AuthenticationForm
from access import throttle as invite_throttle
from points import levels as xp_levels
from points import rules as xp_rules
from points.services import award as award_xp, total_xp
from . import throttle
from .forms import PostForm, ProfileForm, SignUpForm
from .models import Profile, Post, LikePost, FollowersCount
from django.contrib.auth.decorators import login_required


FEED_FOR_YOU = 'for_you'
FEED_FOLLOWING = 'following'
FEED_LIMIT = 50
SEARCH_LIMIT = 30


def safe_next_url(request):
    """The `next` URL from the form or query string, but only if it points at this site."""
    target = request.POST.get('next') or request.GET.get('next') or ''
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return ''


def redirect_back(request, *default_args, **default_kwargs):
    """Redirect to a safe `next` URL from the submitted form, else to the default."""
    target = safe_next_url(request)
    if target:
        return redirect(target)
    return redirect(*default_args, **default_kwargs)


@login_required
def campus(request):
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
    return render(request, 'campus.html', context)


@login_required
def index(request):
    # The Home news feed replaces this redirect; until then Home leads to the photo feed.
    return redirect('campus')


@login_required
def upload(request):
    if request.method != 'POST':
        return redirect('campus')

    form = PostForm(request.POST, {'image': request.FILES.get('image_upload')})
    if form.is_valid():
        post = form.save(commit=False)
        post.user = request.user
        post.save()
        award_xp(request.user, xp_rules.POST_CREATED, key=f'post:{post.pk}')
        messages.success(request, 'Post uploaded successfully!')
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return redirect('campus')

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

    # Only a new like from someone else earns XP, once per person and post, so
    # unliking and liking again cannot be used to farm it.
    if created and post.user_id != request.user.pk:
        award_xp(post.user, xp_rules.LIKE_RECEIVED, key=f'like:{post.pk}:{request.user.pk}')

    return redirect_back(request, 'campus')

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
        'xp_progress': xp_levels.progress(total_xp(user_object)),
    }
    return render(request, 'profile.html', context)

@login_required
def follow(request):
    if request.method != 'POST':
        return redirect('campus')

    target = User.objects.filter(username=request.POST.get('user', '')).first()
    if target is None or target == request.user:
        return redirect('campus')

    deleted, _ = FollowersCount.objects.filter(follower=request.user, user=target).delete()
    if not deleted:
        FollowersCount.objects.get_or_create(follower=request.user, user=target)
    return redirect_back(request, 'profile', pk=target.username)


@login_required
def settings(request):
    user_profile = Profile.objects.get(user=request.user)

    if request.method == 'POST':
        form = ProfileForm(request.POST, request.FILES, instance=user_profile)
        if form.is_valid():
            form.save()
            messages.success(request, 'Your profile has been updated.')
            return redirect('settings')
    else:
        form = ProfileForm(instance=user_profile)

    return render(request, 'settings.html', {'form': form, 'user_profile': user_profile})

@login_required
@require_POST
def logout(request):
    auth.logout(request)
    return redirect('login_or_register')


def login_or_register(request):
    next_url = safe_next_url(request)
    if request.user.is_authenticated:
        return redirect(next_url or '/')

    mode = 'signup' if request.GET.get('mode') == 'signup' else 'signin'
    signin_form = AuthenticationForm(request)
    signup_form = SignUpForm()
    throttled_for = 0

    if request.method == 'POST':
        if 'signup' in request.POST:
            mode = 'signup'
            ip = invite_throttle.client_ip(request)
            throttled_for = invite_throttle.retry_after(ip)
            if not throttled_for:
                signup_form = SignUpForm(request.POST)
                if signup_form.is_valid():
                    user = signup_form.save()
                    if user is not None:
                        auth.login(request, user)
                        return redirect('settings')
                # Only a code that was typed and refused counts as a guess.
                if 'invite_code' in signup_form.errors and request.POST.get('invite_code', '').strip():
                    invite_throttle.record_failure(ip)
        elif 'signin' in request.POST:
            mode = 'signin'
            username = request.POST.get('username', '')
            ip = throttle.client_ip(request)
            throttled_for = throttle.retry_after(username, ip)
            if not throttled_for:
                signin_form = AuthenticationForm(request, data=request.POST)
                if signin_form.is_valid():
                    throttle.reset(username)
                    auth.login(request, signin_form.get_user())
                    return redirect(next_url or '/')
                throttle.record_failure(username, ip)

    response = render(request, 'auth.html', {
        'mode': mode,
        'signin_form': signin_form,
        'signup_form': signup_form,
        'next': next_url,
        'retry_minutes': math.ceil(throttled_for / 60) if throttled_for else 0,
    }, status=429 if throttled_for else 200)
    if throttled_for:
        response['Retry-After'] = str(throttled_for)
    return response
