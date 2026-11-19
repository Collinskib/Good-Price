from django.core.management.base import BaseCommand
from django.contrib.sites.models import Site
from allauth.socialaccount.models import SocialApp, SocialAccount
from decouple import config


class Command(BaseCommand):
    help = 'Set up Google OAuth SocialApp from environment variables'

    def handle(self, *args, **options):
        client_id = config('GOOGLE_OAUTH_CLIENT_ID', default=None)
        client_secret = config('GOOGLE_OAUTH_CLIENT_SECRET', default=None)

        if not client_id or not client_secret:
            self.stdout.write(
                self.style.ERROR('GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET must be set in .env')
            )
            return

        # Get or create the default site
        site, created = Site.objects.get_or_create(
            id=1,
            defaults={
                'domain': '127.0.0.1:8000',
                'name': 'Good Price Wholesale Suppliers'
            }
        )
        
        if created:
            self.stdout.write(self.style.SUCCESS(f'Created default site: {site.domain}'))
        else:
            self.stdout.write(self.style.SUCCESS(f'Using existing site: {site.domain}'))

        # Create or update the Google SocialApp
        social_app, created = SocialApp.objects.update_or_create(
            provider='google',
            defaults={
                'name': 'Google OAuth',
                'client_id': client_id,
                'secret': client_secret,
            }
        )

        if created:
            self.stdout.write(self.style.SUCCESS(f'Created Google SocialApp: {social_app.name}'))
        else:
            self.stdout.write(self.style.SUCCESS(f'Updated Google SocialApp: {social_app.name}'))

        # Add the site to the social app
        if site not in social_app.sites.all():
            social_app.sites.add(site)
            self.stdout.write(self.style.SUCCESS(f'Added site {site.domain} to Google SocialApp'))
        else:
            self.stdout.write(self.style.SUCCESS(f'Site {site.domain} already associated with Google SocialApp'))

        self.stdout.write(self.style.SUCCESS('Google OAuth setup complete!'))
