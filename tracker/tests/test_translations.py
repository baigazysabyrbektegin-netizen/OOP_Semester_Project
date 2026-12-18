import gettext
import io

from django.test import SimpleTestCase

from tracker.translations import MessageExtractor, MoWriter, PoCatalog, PoSyntaxError

SAMPLE_PO = r'''
msgid ""
msgstr ""
"Content-Type: text/plain; charset=UTF-8\n"
"Plural-Forms: nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && "
"n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);\n"

# A comment is ignored.
msgid "Dashboard"
msgstr "Обзор"

msgid "Say \"hi\""
msgstr "Скажи "
"\"привет\""

#, fuzzy
msgid "Not ready"
msgstr "Не готово"

msgid "Untranslated"
msgstr ""

msgctxt "month"
msgid "May"
msgstr "Май"

msgid "%(count)s transaction"
msgid_plural "%(count)s transactions"
msgstr[0] "%(count)s операция"
msgstr[1] "%(count)s операции"
msgstr[2] "%(count)s операций"
'''


def load(po_text):
    catalog = PoCatalog.parse(po_text)
    return catalog, gettext.GNUTranslations(io.BytesIO(MoWriter(catalog).to_bytes()))


class PoCatalogTests(SimpleTestCase):
    def test_parses_entries_and_header(self):
        catalog = PoCatalog.parse(SAMPLE_PO)
        self.assertIn("Plural-Forms", catalog.header.msgstr)
        self.assertEqual(len(catalog.messages()), 6)
        self.assertEqual(catalog.lookup('Say "hi"').msgstr, 'Скажи "привет"')
        self.assertEqual(catalog.lookup("May", msgctxt="month").msgstr, "Май")

    def test_only_finished_translations_are_compiled(self):
        catalog = PoCatalog.parse(SAMPLE_PO)
        compiled = {entry.msgid for entry in catalog.compilable()}
        self.assertNotIn("Not ready", compiled)
        self.assertNotIn("Untranslated", compiled)
        self.assertIn("Dashboard", compiled)

    def test_detects_duplicates(self):
        catalog = PoCatalog.parse('msgid "A"\nmsgstr "1"\n\nmsgid "A"\nmsgstr "2"\n')
        self.assertEqual(catalog.duplicates(), ["A"])

    def test_rejects_broken_lines(self):
        with self.assertRaises(PoSyntaxError) as ctx:
            PoCatalog.parse('msgid "A"\nmsgstr nonsense\n')
        self.assertEqual(ctx.exception.line_number, 2)

    def test_finds_translations_that_are_still_english(self):
        catalog = PoCatalog.parse(
            'msgid "Save"\nmsgstr "Save"\n\n'
            'msgid "%(code)s"\nmsgstr "%(code)s"\n\n'
            '#, same-as-source\nmsgid "BudgetWise"\nmsgstr "BudgetWise"\n\n'
            'msgid "%(n)s set"\nmsgid_plural "%(n)s sets"\nmsgstr[0] "%(n)s set"\nmsgstr[1] "%(n)s sets"\n\n'
            'msgid "Back"\nmsgstr "Артка"\n'
        )
        # Placeholders only, or explicitly marked, do not count.
        self.assertEqual([e.msgid for e in catalog.copied_from_source()], ["Save", "%(n)s set"])


class MoWriterTests(SimpleTestCase):
    """The compiled bytes must be readable by Python's own gettext module."""

    def test_singular_and_context_messages(self):
        _, translations = load(SAMPLE_PO)
        self.assertEqual(translations.gettext("Dashboard"), "Обзор")
        self.assertEqual(translations.pgettext("month", "May"), "Май")
        self.assertEqual(translations.gettext("Not ready"), "Not ready")

    def test_russian_plural_forms(self):
        _, translations = load(SAMPLE_PO)
        forms = {
            n: translations.ngettext("%(count)s transaction", "%(count)s transactions", n) % {"count": n}
            for n in (1, 3, 5, 11, 21, 22)
        }
        self.assertEqual(forms[1], "1 операция")
        self.assertEqual(forms[3], "3 операции")
        self.assertEqual(forms[5], "5 операций")
        self.assertEqual(forms[11], "11 операций")
        self.assertEqual(forms[21], "21 операция")
        self.assertEqual(forms[22], "22 операции")


class MessageExtractorTests(SimpleTestCase):
    def test_finds_template_tags(self):
        template = """
        {% load i18n %}
        <h1>{% translate "Budgets" %}</h1>
        <p>{% blocktranslate trimmed with name=user.name %}
            Hi, {{ name }}! 100% ready.
        {% endblocktranslate %}</p>
        {% blocktranslate count counter=n %}{{ counter }} item{% plural %}{{ counter }} items{% endblocktranslate %}
        {{ day|date:_("M j, Y") }}
        """
        found = {(m.msgid, m.msgid_plural) for m in MessageExtractor.from_template(template)}
        self.assertEqual(
            found,
            {
                ("Budgets", None),
                ("Hi, %(name)s! 100%% ready.", None),
                ("%(counter)s item", "%(counter)s items"),
                ("M j, Y", None),
            },
        )

    def test_finds_python_calls(self):
        code = (
            "from django.utils.translation import gettext as _, gettext_lazy, ngettext, pgettext\n"
            "a = _('Saved.')\n"
            "b = gettext_lazy('Cash')\n"
            "c = ngettext('%(n)s day', '%(n)s days', 2)\n"
            "d = pgettext('month', 'May')\n"
            "e = _(variable)\n"
        )
        found = {(m.msgctxt, m.msgid, m.msgid_plural) for m in MessageExtractor.from_python(code)}
        self.assertEqual(
            found,
            {
                (None, "Saved.", None),
                (None, "Cash", None),
                (None, "%(n)s day", "%(n)s days"),
                ("month", "May", None),
            },
        )


class ProjectCatalogTests(SimpleTestCase):
    """Every string marked for translation must have a real Russian and Kyrgyz translation."""

    def test_kyrgyz_catalogue_is_complete(self):
        from django.conf import settings

        from tracker.management.commands.compile_translations import project_extractor

        catalog = PoCatalog.from_file(settings.BASE_DIR / "locale/ky/LC_MESSAGES/django.po")
        missing = [f"{m.msgid!r} ({m.source})" for m in project_extractor().missing_from(catalog)]
        self.assertEqual(missing, [], "Untranslated strings:\n" + "\n".join(missing))

    def test_russian_catalogue_is_complete(self):
        from django.conf import settings

        from tracker.management.commands.compile_translations import project_extractor

        catalog = PoCatalog.from_file(settings.BASE_DIR / "locale/ru/LC_MESSAGES/django.po")
        missing = [f"{m.msgid!r} ({m.source})" for m in project_extractor().missing_from(catalog)]
        self.assertEqual(missing, [], "Untranslated strings:\n" + "\n".join(missing))

    def test_no_translation_is_still_english(self):
        from django.conf import settings

        for language, _name in settings.LANGUAGES:
            po_path = settings.BASE_DIR / f"locale/{language}/LC_MESSAGES/django.po"
            if not po_path.exists():
                continue
            with self.subTest(language=language):
                copied = [repr(e.msgid) for e in PoCatalog.from_file(po_path).copied_from_source()]
                self.assertEqual(copied, [], "Still in English:\n" + "\n".join(copied))

    def test_compiled_file_is_up_to_date(self):
        from django.conf import settings

        po_path = settings.BASE_DIR / "locale/ru/LC_MESSAGES/django.po"
        expected = MoWriter(PoCatalog.from_file(po_path)).to_bytes()
        self.assertEqual(
            po_path.with_suffix(".mo").read_bytes(),
            expected,
            "django.mo is out of date: run 'python manage.py compile_translations'.",
        )

    def test_kyrgyz_compiled_file_is_up_to_date(self):
        from django.conf import settings

        po_path = settings.BASE_DIR / "locale/ky/LC_MESSAGES/django.po"
        expected = MoWriter(PoCatalog.from_file(po_path)).to_bytes()
        self.assertEqual(
            po_path.with_suffix(".mo").read_bytes(),
            expected,
            "Kyrgyz django.mo is out of date: run 'python manage.py compile_translations'.",
        )
