"""G5 review-only excerpt export. Preserve untouched Excel parts byte for byte."""
from zipfile import ZipFile
from xml.sax.saxutils import escape
from openpyxl import load_workbook
from .g5scan import ROOT,read,Path,sha256_file

# English visual descriptions keyed only to the frozen review, never used for inference.
STORIES=[
('Breaking News Shows Meeting And Airport Footage',
 'The breaking news coverage includes images of a meeting and scenes at an airport during the same thirty seconds of reporting.'),
('Reporter Appears Alongside Footage Of Rescue Efforts',
 'The report shows scenes from a rescue operation and includes a reporter before a promotional strip appears around the news footage.'),
('Studio Anchor Appears After Brief Channel Ident',
 'The coverage moves from a reporter to a short channel ident before returning to the studio for the next anchor appearance.'),
('Political Discussion Brings Panelists Together On Screen',
 'A split screen shows several participants during a political discussion that continues as an advertising frame appears around the panel.'),
('Political Panel Returns To The Full Screen',
 'The panel discussion continues after the advertising frame disappears and viewers can again see the discussion across the full screen.'),
('Interviews And Crowd Scenes Feature In Coverage',
 'The news footage shows interviews and views of a crowd in the brief interval before a branded frame appears on screen.'),
('Studio Anchor Follows Footage Of The Crowd',
 'The news coverage moves from scenes of a crowd to an anchor in the studio before the channel signals a break.'),
('Breaking News Returns To The Studio After Reporting',
 'A reporter appears before a short channel ident leads into the studio presentation and the next part of the breaking news coverage.'),
('Snow Coverage Shows Roads And Visiting Tourists',
 'The news footage shows roads and tourists in snowy surroundings while a news ticker runs across the lower part of the screen.'),
('News Anchor Appears In Studio Before Break',
 'The studio anchor appears briefly before the channel shows an animated ident and a sponsor message ahead of the commercial break.'),
('Anchor Briefly Returns Before A Programme Preview',
 'The anchor appears briefly between a sponsor message and a preview that shows viewers the time of an upcoming programme.')]


def clock(s):
    return f'{s//3600:02}:{s//60%60:02}:{s%60:02}'


def run():
    template=Path('templates/Template.xlsx')
    out=ROOT/'AI_review_sample.xlsx'
    rows=read(ROOT/'reference.json')
    if sha256_file(ROOT/'reference.json').upper()!='83E1B3E5C706D97E907F2F7A50D88FFDC1FAEEB82A00767D37797FF18C04EE1A':
        raise ValueError('reference changed')
    stories=iter(STORIES)
    with ZipFile(template) as z,ZipFile(out,'w') as dest:
        for part in z.infolist():
            data=z.read(part)
            if part.filename=='xl/worksheets/sheet1.xml':
                sheet=data.decode()
                for i,r in enumerate(rows,2):
                    k=r['category']
                    ad=k in ('sponsor','full','overlay')
                    genre=dict(sponsor='Sponsorship',full='Full-screen commercial',overlay='Overlay',promo='Channel promotion',editorial='News').get(k)
                    kind='Commercial' if ad else dict(editorial='News',promo='Promo').get(k,'Unknown')
                    dur=r['duration_ms']//1000
                    values=dict(A=i-1,B='Aaj Tak',C=kind,L='Hindi',P=genre,T=clock(r['start']//1000),
                                V=clock(r['end']//1000),W=dur/86400,X=dur)
                    if k!='unknown':
                        values.update(D=int(ad),E=int(k=='promo'))
                    if ad:
                        values.update(F=r['brand'],G=r['product'])
                    if k=='editorial':
                        title,sub=next(stories)
                        assert 7<=len(title.split())<=8 and 20<=len(sub.split())<=25,(title,sub)
                        values.update(N=title,O=sub)
                        if 'Panel' in title:
                            values.update(C='Discussion',P='Politics')
                    content=''
                    for col,val in sorted(values.items()):
                        if val is None:
                            continue
                        style=' s="3"' if col=='W' else ''
                        text=f' t="inlineStr"><is><t>{escape(val)}</t></is>' if isinstance(val,str) else f'><v>{val}</v>'
                        content+=f'<c r="{col}{i}"{style}{text}</c>'
                    marker=f'<c r="W{i}" s="3"/>'
                    assert sheet.count(marker)==1
                    sheet=sheet.replace(marker,content)
                data=sheet.encode()
            dest.writestr(part,data)
    src=load_workbook(template).active
    dst=load_workbook(out).active
    assert src.title==dst.title and src.dimensions==dst.dimensions
    assert [c.value for c in src[1]]==[c.value for c in dst[1]]
    for i,r in enumerate(rows,2):
        assert dst[f'A{i}'].value==i-1 and dst[f'W{i}'].value.total_seconds()==r['duration_ms']/1000
        assert dst[f'T{i}'].value==clock(r['start']//1000) and dst[f'V{i}'].value==clock(r['end']//1000)
    print('Verified',len(rows),out)


if __name__=='__main__':
    run()
