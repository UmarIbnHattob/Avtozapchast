"""Menejer yoki admin hisobini yaratish / yangilash.

    python manage.py create_manager ali                       # parol so'raladi
    python manage.py create_manager ali 'Parol-123' --telegram-id 123456789
    python manage.py create_manager boss 'Parol-123' --admin

Foydalanuvchi mavjud bo'lsa — berilgan qiymatlar (parol, Telegram ID, rol) yangilanadi.
Telegram ID ni bilish uchun: Telegram'da @userinfobot ga yozing.
"""

import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = "Menejer (yoki --admin bilan administrator) hisobini yaratadi yoki yangilaydi."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("password", nargs="?", help="berilmasa, xavfsiz so'raladi")
        parser.add_argument("--telegram-id", type=int, help="bot tugmalari va xabarlar uchun Telegram ID")
        parser.add_argument("--admin", action="store_true", help="administrator (barcha sozlamalar)")
        parser.add_argument("--name", default="", help="ism (xabarlarda ko'rinadi)")
        parser.add_argument("--no-input", action="store_true", help="parol so'ralmaydi (mavjud hisob uchun)")

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        username = options["username"].strip()
        if not username:
            raise CommandError("Foydalanuvchi nomi bo'sh bo'lmasligi kerak.")
        try:
            User.username_validator(username)
        except ValidationError as exc:
            raise CommandError(
                "Foydalanuvchi nomida faqat harf, raqam va @ . + - _ belgilari bo'lishi mumkin (bo'shliqsiz)."
            ) from exc
        user = User.objects.filter(username=username).first()
        created = user is None
        if created:
            user = User(username=username)

        password = options["password"]
        if password is None and (created or not options["no_input"]):
            if options["no_input"]:
                raise CommandError("Yangi hisob uchun parol kerak.")
            password = self._ask_password(allow_empty=not created)

        telegram_id = options["telegram_id"]
        if telegram_id is not None:
            if telegram_id <= 0:
                raise CommandError(
                    "Telegram ID musbat son bo'lishi kerak (shaxsiy akkaunt ID si; guruh chati emas). "
                    "Bilish uchun Telegram'da @userinfobot ga yozing."
                )
            if User.objects.filter(telegram_id=telegram_id).exclude(pk=user.pk).exists():
                raise CommandError(f"Telegram ID {telegram_id} boshqa xodimga biriktirilgan.")
            user.telegram_id = telegram_id
        if options["name"]:
            user.first_name = options["name"][:150]

        if options["admin"]:
            user.role = User.Role.ADMIN
            user.is_superuser = True
        elif created:
            user.role = User.Role.MANAGER
        user.is_staff = True
        user.is_active = True

        if password:
            try:
                validate_password(password, user)
            except ValidationError as exc:
                raise CommandError(" ".join(exc.messages)) from exc
            user.set_password(password)
        try:
            user.full_clean(exclude=["password"])
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        user.save()

        role = "admin" if user.is_admin_role else "menejer"
        action = "yaratildi" if created else "yangilandi"
        self.stdout.write(self.style.SUCCESS(f"{role} '{user.username}' {action}."))
        if not user.telegram_id:
            self.stdout.write(
                "Telegram ID berilmagan — yangi so'rov xabarlari kelmaydi. Keyin qo'shing: "
                f"create_manager {user.username} --telegram-id <ID> --no-input"
            )

    def _ask_password(self, allow_empty: bool) -> str:
        try:
            for _attempt in range(3):
                first = getpass.getpass("Parol: ")
                if not first:
                    if allow_empty:
                        return ""
                    self.stderr.write("Parol bo'sh bo'lmasligi kerak.")
                    continue
                if first != getpass.getpass("Parolni takrorlang: "):
                    self.stderr.write("Parollar mos emas.")
                    continue
                return first
        except (EOFError, KeyboardInterrupt) as exc:
            raise CommandError(
                "Parol kiritilmadi (terminal yo'q). Parolni buyruqda bering yoki `docker compose exec` ni -T siz "
                "ishga tushiring."
            ) from exc
        raise CommandError("Parol kiritilmadi.")
