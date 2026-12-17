"""The interface can be switched between English, Russian and Kyrgyz."""

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from .helpers import D, TrackerTestMixin


class ResetLanguageMixin:
    """Requests activate their language for the whole thread; undo it after each test."""

    def setUp(self):
        super().setUp()
        self.addCleanup(translation.activate, settings.LANGUAGE_CODE)


class LanguageSwitchTests(ResetLanguageMixin, TrackerTestMixin, TestCase):
    def switch_to(self, code, next_url="/"):
        return self.client.post(reverse("set_language"), {"language": code, "next": next_url})

    def test_english_is_the_default(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, '<html lang="en">')
        self.assertContains(response, 'value="ru"')
        self.assertContains(response, 'value="ky"')

    def test_switching_to_russian_is_remembered(self):
        response = self.switch_to("ru", next_url=reverse("login"))
        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)
        self.assertEqual(self.client.cookies[settings.LANGUAGE_COOKIE_NAME].value, "ru")

        page = self.client.get(reverse("login"))
        self.assertContains(page, '<html lang="ru">')
        self.assertContains(page, 'aria-label="Язык"')

    def test_browser_language_is_used_when_nothing_was_chosen(self):
        response = self.client.get(reverse("home"), HTTP_ACCEPT_LANGUAGE="ru-RU,ru;q=0.9")
        self.assertContains(response, '<html lang="ru">')

    def test_switching_to_kyrgyz_is_remembered(self):
        response = self.switch_to("ky", next_url=reverse("login"))
        self.assertRedirects(response, reverse("login"), fetch_redirect_response=False)
        self.assertEqual(self.client.cookies[settings.LANGUAGE_COOKIE_NAME].value, "ky")
        page = self.client.get(reverse("login"))
        self.assertContains(page, '<html lang="ky">')
        self.assertContains(page, 'aria-label="Тил"')


    def test_switch_is_shown_in_settings(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("settings"))
        self.assertContains(response, 'class="lang-switch"')
        self.assertContains(response, reverse("set_language"))

    def test_languages_are_named_in_their_own_language(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "ru"
        response = self.client.get(reverse("home"))
        self.assertContains(response, 'title="English"')
        self.assertContains(response, 'title="Русский"')
        self.assertContains(response, 'title="Кыргызча"')

    def test_unknown_language_is_ignored(self):
        self.switch_to("xx")
        response = self.client.get(reverse("home"))
        self.assertContains(response, '<html lang="en">')


class KyrgyzPublicPageTests(ResetLanguageMixin, TrackerTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "ky"

    def test_landing_page(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, '<html lang="ky">')
        self.assertContains(response, "Жеке чыгымдар китеби")
        self.assertContains(response, "Айлык бюджеттер")

    def test_settings_page(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("settings"))
        self.assertContains(response, "Жөндөөлөр")
        self.assertContains(response, "Тандоо параметрлери")
        self.assertContains(response, "Караңгы режим")


class RussianPublicPageTests(ResetLanguageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "ru"

    def test_landing_page(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Ваша книга<br>расходов за месяц", html=False)
        self.assertContains(response, "Месячные бюджеты")

    def test_login_and_register_pages(self):
        self.assertContains(self.client.get(reverse("login")), "С возвращением")
        register = self.client.get(reverse("register"))
        self.assertContains(register, "Создайте аккаунт")
        # Django's own form labels come with Django's Russian translation.
        self.assertContains(register, "Подтверждение пароля")


class RussianPageTests(ResetLanguageMixin, TrackerTestMixin, TestCase):
    """Pages render their text in Russian once Russian is chosen."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "ru"

    def test_sidebar_navigation(self):
        response = self.client.get(reverse("dashboard"))
        for text in ("Новая операция", "Главная", "Операции", "Бюджеты", "Счета", "Категории", "Настройки"):
            self.assertContains(response, text)
        self.assertNotContains(response, "Log out")

    def test_profile_and_settings_pages(self):
        profile = self.client.get(reverse("profile"))
        for text in ("Мой профиль", "Имя пользователя", "Выйти"):
            self.assertContains(profile, text)

        settings_page = self.client.get(reverse("settings"))
        for text in ("Настройки", "Тёмная тема", "Основная валюта", "Сохранить основную валюту", "Выйти"):
            self.assertContains(settings_page, text)

    def test_dashboard(self):
        response = self.client.get(reverse("dashboard"))
        for text in ("Привет, Alice", "Обзор в USD", "Чистые сбережения", "Последние операции"):
            self.assertContains(response, text)
        self.assertNotContains(response, "Recent activity")

    def test_transaction_pages(self):
        txn = self.record("12.00", description="Bread")
        listing = self.client.get(reverse("transaction-list"))
        self.assertContains(listing, "1 операция")
        self.assertContains(listing, "Применить фильтры")
        self.record("3.00", description="Milk")
        self.assertContains(self.client.get(reverse("transaction-list")), "2 операции")

        detail = self.client.get(txn.get_absolute_url())
        self.assertContains(detail, "Подробности")
        self.assertContains(detail, "Все операции")

        form = self.client.get(reverse("transaction-create"))
        self.assertContains(form, "Как работают правила")
        self.assertContains(form, "<strong>Наличные</strong> не могут уйти в минус.", html=False)

    def test_account_pages(self):
        for _ in range(5):
            self.record("1.00", account=self.cash)
        listing = self.client.get(reverse("account-list"))
        self.assertContains(listing, "Новый счёт")
        self.assertContains(listing, "5 операций")
        detail = self.client.get(self.cash.get_absolute_url())
        self.assertContains(detail, "Доступно для трат")
        self.assertContains(detail, "Показать все (5)")

    def test_budget_pages(self):
        self.make_budget("100.00")
        self.record("30.00")
        listing = self.client.get(reverse("budget-list"))
        self.assertContains(listing, "Типы бюджетов")
        self.assertContains(listing, "В норме")
        self.assertContains(listing, "Осталось USD $70.00")
        form = self.client.get(reverse("budget-create"))
        self.assertContains(form, "Сохранить бюджет")

    def test_category_and_admin_pages(self):
        self.assertContains(self.client.get(reverse("category-list")), "Категории расходов")
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("manage-dashboard")), "Стандартные категории")

    def test_not_found_page(self):
        with self.settings(DEBUG=False):
            response = self.client.get("/no-such-page/")
        self.assertContains(response, "Страница не найдена", status_code=404)

    def test_account_rules_speak_russian(self):
        from tracker.domain.exceptions import InsufficientFundsError

        with translation.override("ru"):
            self.assertEqual(self.cash.type_label, "Наличные")
            self.assertEqual(self.cash.limit_description(), "Овердрафт не разрешён")
            with self.assertRaises(InsufficientFundsError) as ctx:
                self.cash.withdraw(D("500.00"))
        self.assertIn("Недостаточно наличных", ctx.exception.message)

    def test_form_labels_and_errors(self):
        response = self.client.post(reverse("account-create"), {"name": "Wallet", "kind": "cash", "currency": "USD", "credit_limit": "0", "opening_balance": "0"})
        self.assertContains(response, "Начальный баланс")
        self.assertContains(response, "У вас уже есть счёт с таким названием.")
        listing = self.client.get(reverse("transaction-list"), {"min_amount": "5", "max_amount": "1"})
        self.assertContains(listing, "Сначала новые")
        self.assertContains(listing, "Максимум должен быть больше минимума.")

    def test_budget_policy_messages_speak_russian(self):
        from tracker.models import Budget

        self.make_budget("50.00", policy=Budget.Policy.STRICT)
        with translation.override("ru"):
            decision = self.make_budget("10.00", category=self.eating_out).get_policy().evaluate(D("25.00"))
            strict = Budget.objects.get(category=self.groceries).get_policy().evaluate(D("80.00"))
        self.assertIn("Вы превысили бюджет", decision.message)
        self.assertIn("укажите причину", strict.message)

    def test_precision_message_uses_russian_plurals(self):
        from tracker.domain.formatting import currency_precision_message

        with translation.override("ru"):
            self.assertIn("не более 2 знаков", currency_precision_message("USD"))
            self.assertIn("не более 3 знаков", currency_precision_message("KWD"))
            self.assertIn("должны быть целыми", currency_precision_message("JPY"))

    def test_success_messages_and_delete_page(self):
        response = self.client.post(reverse("account-create"), {"name": "Savings", "kind": "bank", "currency": "USD", "credit_limit": "0", "opening_balance": "10"}, follow=True)
        self.assertContains(response, "Счёт «Savings» создан.")
        txn = self.record("5.00")
        confirm = self.client.get(reverse("transaction-delete", args=[txn.pk]))
        self.assertContains(confirm, "Удалить операцию?")

    def test_default_categories_have_russian_names(self):
        from tracker.models import Category

        own = Category.objects.create(owner=self.user, name="Groceries", kind="expense")
        with translation.override("ru"):
            self.assertEqual(self.groceries.display_name, "Продукты")
            self.assertEqual(str(self.salary), "Зарплата")
            self.assertEqual(own.display_name, "Groceries")  # a user's own name is kept as typed
        self.assertEqual(self.groceries.display_name, "Groceries")
        self.record("9.00", category=self.eating_out)
        self.assertContains(self.client.get(reverse("dashboard")), "Кафе и рестораны")
        self.assertContains(self.client.get(reverse("category-create")), "Питомцы")

    def test_javascript_text_is_translated(self):
        response = self.client.get(reverse("transaction-create"))
        self.assertEqual(response.context["JS_STRINGS"]["noCurrencies"], "Подходящих валют нет")
        self.assertContains(response, 'id="bw-strings"')

    def test_dates_use_russian_formats(self):
        from datetime import date

        from django.template import Context, Template

        template = Template('{% load i18n %}{{ day|date:_("M j, Y") }} | {{ day|date:_("l, F j, Y") }}')
        with translation.override("ru"):
            text = template.render(Context({"day": date(2026, 12, 16)}))
        self.assertEqual(text, "16 дек 2026 | Среда, 16 декабря 2026")


class KyrgyzPageTests(ResetLanguageMixin, TrackerTestMixin, TestCase):
    """Pages, forms and messages are in Kyrgyz once Kyrgyz is chosen."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "ky"

    def test_page_text(self):
        self.assertContains(self.client.get(reverse("budget-list")), "Категория үчүн чыгым лимитин коюп")
        self.assertContains(self.client.get(reverse("category-list")), "Негизги категориялар баарына жалпы.")
        self.assertContains(self.client.get(reverse("account-list")), "Ар бир эсеп түрүнүн өзүнүн чыгым эрежеси бар.")
        self.client.force_login(self.staff)
        admin_page = self.client.get(reverse("manage-dashboard"))
        self.assertContains(admin_page, "Колдонуучулар")
        self.assertNotContains(admin_page, "Open Django admin")

    def test_form_labels_and_errors(self):
        response = self.client.post(
            reverse("account-create"),
            {"name": "Wallet", "kind": "cash", "currency": "USD", "credit_limit": "0", "opening_balance": "0"},
        )
        self.assertContains(response, "Баштапкы баланс")
        self.assertContains(response, "Сизде мындай аталыштагы эсеп мурунтан эле бар.")
        listing = self.client.get(reverse("transaction-list"), {"min_amount": "5", "max_amount": "1"})
        self.assertContains(listing, "Адегенде жаңылары")
        self.assertContains(listing, "Максимум минимумдан чоң болушу керек.")

    def test_business_rule_and_view_messages(self):
        from tracker.models import Budget

        self.make_budget("50.00", policy=Budget.Policy.STRICT)
        with translation.override("ky"):
            warning = self.make_budget("10.00", category=self.eating_out).get_policy().evaluate(D("25.00"))
            strict = Budget.objects.get(category=self.groceries).get_policy().evaluate(D("80.00"))
        self.assertIn("ашып кеттиңиз", warning.message)
        self.assertIn("Сактоо үчүн себебин жазыңыз.", strict.message)

        response = self.client.post(
            reverse("transaction-create"),
            {
                "kind": "expense", "amount": "5.00", "currency": "USD", "description": "Tea",
                "category": self.eating_out.pk, "account": self.bank.pk, "date": self.today.isoformat(),
            },
            follow=True,
        )
        self.assertContains(response, "Жазылды: Чыгым")

    def test_default_categories_and_icons(self):
        from tracker.models import Category

        own = Category.objects.create(owner=self.user, name="Eating Out", kind="expense")
        with translation.override("ky"):
            self.assertEqual(self.eating_out.display_name, "Кафе жана ресторандар")
            self.assertEqual(str(self.salary), "Айлык акы")
            self.assertEqual(own.display_name, "Eating Out")  # a user's own name is kept as typed
        self.record("9.00", category=self.eating_out)
        self.assertContains(self.client.get(reverse("dashboard")), "Кафе жана ресторандар")
        self.assertContains(self.client.get(reverse("category-create")), "Үй жаныбарлары")

    def test_javascript_text(self):
        response = self.client.get(reverse("transaction-create"))
        strings = response.context["JS_STRINGS"]
        self.assertEqual(strings["noCurrencies"], "Дал келген валюта жок")
        self.assertEqual(strings["currencyPlaceholder"], "Валютанын кодун же аталышын жазыңыз")

    def test_dates_use_kyrgyz_formats(self):
        from datetime import date

        from django.template import Context, Template

        template = Template('{% load i18n %}{{ day|date:_("M j, Y") }} | {{ day|date:_("l, F j, Y") }}')
        with translation.override("ky"):
            text = template.render(Context({"day": date(2026, 12, 16)}))
        self.assertEqual(text, "16 Дек 2026 | Шаршемби, 16 Декабрь 2026 ж.")
