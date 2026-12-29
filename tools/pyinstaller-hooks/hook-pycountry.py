"""LocaPort reads ISO databases directly and never loads gettext catalogs."""

from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files("pycountry", subdir="databases")
