"""``manage.py compile_translations`` - build ``.mo`` files from ``.po`` files.

A pure-Python stand-in for Django's ``compilemessages`` (which needs GNU
gettext's ``msgfmt``). Run it after editing ``locale/*/LC_MESSAGES/django.po``.

``--check`` also lists every string marked for translation in the templates
and Python code that has no translation yet, and every entry whose
translation is only the English text copied over, and fails if there are any.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from tracker.translations import MessageExtractor, MoWriter, PoCatalog, PoSyntaxError, mo_path_for


PYTHON_PACKAGES = ["config", "tracker", "users"]


def project_extractor() -> MessageExtractor:
    template_dirs = [folder for engine in settings.TEMPLATES for folder in engine.get("DIRS", [])]
    return MessageExtractor(template_dirs, [settings.BASE_DIR / name for name in PYTHON_PACKAGES])


def find_po_files() -> list[Path]:
    files = []
    for folder in settings.LOCALE_PATHS:
        files.extend(sorted(Path(folder).glob("*/LC_MESSAGES/*.po")))
    return files


class Command(BaseCommand):
    help = "Compile the project's .po translation files into .mo files (no GNU gettext needed)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--check",
            action="store_true",
            help="Also fail if a marked string has no translation or is still in English.",
        )

    def handle(self, *args, **options):
        po_files = find_po_files()
        if not po_files:
            raise CommandError("No .po files found in LOCALE_PATHS.")
        for po_path in po_files:
            try:
                catalog = PoCatalog.from_file(po_path)
            except PoSyntaxError as exc:
                raise CommandError(str(exc)) from exc
            duplicates = catalog.duplicates()
            if duplicates:
                raise CommandError(f"{po_path}: duplicate messages: {', '.join(map(repr, duplicates))}")
            mo_path = MoWriter(catalog).write(mo_path_for(po_path))
            done = len(catalog.compilable()) - (1 if catalog.header else 0)
            total = len(catalog.messages())
            self.stdout.write(f"{mo_path.relative_to(settings.BASE_DIR)}: {done} of {total} messages translated")
            if options["check"]:
                self.check_catalog(po_path, catalog)

    def check_catalog(self, po_path, catalog):
        missing = project_extractor().missing_from(catalog)
        for message in missing:
            self.stderr.write(f"  missing: {message.msgid!r}  ({message.source})")
        copied = catalog.copied_from_source()
        for entry in copied:
            self.stderr.write(f"  still English: {entry.msgid!r}")
        problems = []
        if missing:
            problems.append(f"{len(missing)} marked string(s) have no translation")
        if copied:
            problems.append(f"{len(copied)} translation(s) are still the English text")
        if problems:
            raise CommandError(f"{po_path}: {'; '.join(problems)}.")
