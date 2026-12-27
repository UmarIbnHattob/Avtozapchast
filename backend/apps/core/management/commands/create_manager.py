"""Sayt egasi, admin yoki menejer hisobini yaratish / yangilash.

    python manage.py create_manager boss --owner --telegram-id 123456789   # sayt egasi (bitta), parol so'raladi
    python manage.py create_manager ali 'Parol-123' --telegram-id 987654321 # menejer
    python manage.py create_manager vali 'Parol-123' --admin               # administrator (superuser emas)
    python manage.py create_manager yangi --owner --transfer-owner         # egalikni boshqa hisobga o'tkazish

Odatda faqat egasi buyruq bilan yaratiladi — adminlar va menejerlarni ega menejer panelida (Menyu → Xodimlar) qo'shadi.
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
    help = "Sayt egasi (--owner), administrator (--admin) yoki menejer hisobini yaratadi yoki yangilaydi."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("password", nargs="?", help="berilmasa, xavfsiz so'raladi")
        parser.add_argument("--telegram-id", type=int, help="bot tugmalari va xabarlar uchun Telegram ID")
        role = parser.add_mutually_exclusive_group()
        role.add_argument("--owner", action="store_true", help="sayt egasi (yagona; xodimlarni faqat u qo'shadi)")
        role.add_argument("--admin", action="store_true", help="administrator (huquqlari menejer bilan bir xil; superuser emas)")
        role.add_argument("--manager", action="store_true", help="menejer roliga o'tkazish (mavjud hisob uchun)")
        parser.add_argument(
            "--transfer-owner", action="store_true",
            help="--owner bilan: boshqa ega mavjud bo'lsa, egalikni shu hisobga o'tkazish (eskisi admin bo'ladi)",
        )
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

        previous_owner = None
        if options["transfer_owner"] and not options["owner"]:
            raise CommandError("--transfer-owner faqat --owner bilan ishlatiladi.")
        if options["owner"]:
            previous_owner = User.objects.filter(role=User.Role.OWNER).exclude(pk=user.pk).first()
            if previous_owner and not options["transfer_owner"]:
                raise CommandError(
                    f"Sayt egasi allaqachon bor: '{previous_owner.username}'. Ega faqat bitta bo'ladi. "
                    "Egalikni o'tkazish uchun --transfer-owner qo'shing."
                )
            user.role = User.Role.OWNER
        elif options["admin"]:
            if user.role == User.Role.OWNER:
                raise CommandError("Egani boshqa rolga o'tkazib bo'lmaydi — avval egalikni boshqa hisobga o'tkazing.")
            user.role = User.Role.ADMIN
        elif options["manager"]:
            if user.role == User.Role.OWNER:
                raise CommandError("Egani boshqa rolga o'tkazib bo'lmaydi — avval egalikni boshqa hisobga o'tkazing.")
            user.role = User.Role.MANAGER
        elif created:
            user.role = User.Role.MANAGER
        # superuser — faqat ega (User.save roldan kelib chiqib belgilaydi)
        user.is_staff = True
        user.is_active = True

        if previous_owner is not None:
            # Eski ega admin bo'ladi (bir vaqtda ikki ega bo'lmasligi uchun avval u saqlanadi)
            previous_owner.role = User.Role.ADMIN
            previous_owner.save()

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

        if user.is_owner:
            # Ega yagona superuser: avval yaratilgan boshqa superuserlar oddiy admin bo'ladi
            for other in User.objects.filter(is_superuser=True).exclude(pk=user.pk):
                if other.role == User.Role.MANAGER:
                    other.save()  # User.save superuser belgisini olib tashlaydi
                else:
                    other.role = User.Role.ADMIN
                    other.save()
                self.stdout.write(f"'{other.username}' endi superuser emas (rol: {other.get_role_display()}).")

        role = {User.Role.OWNER: "sayt egasi", User.Role.ADMIN: "admin"}.get(user.role, "menejer")
        action = "yaratildi" if created else "yangilandi"
        self.stdout.write(self.style.SUCCESS(f"{role} '{user.username}' {action}."))
        if previous_owner is not None:
            self.stdout.write(f"Egalik o'tkazildi: '{previous_owner.username}' endi admin.")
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
