import re,urllib.request
for i in ('15124068','15123950','15124064'):
    try:
        h=urllib.request.urlopen(urllib.request.Request(f'https://www.data.go.kr/data/{i}/fileData.do',headers={'User-Agent':'Mozilla/5.0'}),timeout=40).read().decode()
        print('PAGE',i,len(h),re.findall(r'<title>(.*?)</title>',h,re.S)[:1])
        for m in re.finditer(r'(fn_fileDataDown|publicDataDetailPk|atchFileId|바로가기|contentUrl|fileDetailSn|다운로드)',h): print('LINK',i,h[max(0,m.start()-120):m.end()+160].replace('\n',' ')[:280])
    except Exception as e: print('PAGE',i,repr(e))
