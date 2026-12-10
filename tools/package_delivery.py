"""Produce a portable source archive and copy the verified outputs into Cloud downloads."""
from pathlib import Path
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
DIST=ROOT/'dist'
DOWNLOADS=ROOT.parent/'shared/downloads'
ARCHIVE=DIST/'PaloAltoHousing-source.zip'

def main():
    paths=['README.md','PROGRESS.md','.gitignore','requirements-dev.txt','LICENSE-NOTICES.txt']
    sources=[ROOT/x for x in paths]
    for folder in ['tools','web','research','simulation','tests','data/geography','data/processed']:
        sources.extend(p for p in (ROOT/folder).rglob('*') if p.is_file() and
          '__pycache__' not in p.parts and 'work' not in p.parts and 'part' not in p.suffix and 'pilot' not in p.parts)
    with ZipFile(ARCHIVE,'w',compression=ZIP_DEFLATED,compresslevel=6) as zip_file:
        for path in sorted(sources):
            zip_file.write(path,'PaloAltoHousing/'+path.relative_to(ROOT).as_posix())
    assert DOWNLOADS.is_dir(),DOWNLOADS
    for name in ['PaloAltoHousing.html',ARCHIVE.name,'chromium-housing.png','chromium-detail.png',
                 'chromium-traffic.png','chromium-difference.png','chromium-verification.json','webkit-verification.json','data-verification.json']:
        path=DIST/name
        if path.exists():
            result=shutil.copy2(path,DOWNLOADS/name)
            print(result,path.stat().st_size)

if __name__=='__main__':main()
