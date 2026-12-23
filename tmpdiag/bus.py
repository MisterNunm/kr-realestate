import json,os,re,sys,urllib.parse,urllib.request,datetime
KEY=os.environ['KEY']
def get(u,t=30):
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=t); return r.read()
    except Exception as e:
        return ('ERR '+type(e).__name__+' '+str(getattr(e,'code',''))+' '+str(getattr(e,'reason',''))).encode()
def show(n,b,l=1200):
    s=b.decode('utf-8','replace').replace(KEY,'***').replace(urllib.parse.quote(KEY,safe=''),'***').replace('\n',' ')
    print('OUT',n,len(b),s[:l])
k='serviceKey='+(KEY if '%' in KEY else urllib.parse.quote(KEY,safe=''))
T='https://apis.data.go.kr/1613000/BusRouteInfoInqireService/'
show('tago cities',get(T+'getCtyCodeList?_type=json&'+k),3500)
b=get(T+'getRouteNoList?_type=json&cityCode=23&numOfRows=1000&pageNo=1&'+k); show('tago incheon',b)
try:
    it=json.loads(b)['response']['body']; print('OUT total',it['totalCount']); r=it['items']['item'][5]['routeid']
    show('tago info',get(T+f'getRouteInfoIem?_type=json&cityCode=23&routeId={r}&'+k)); show('tago stops',get(T+f'getRouteAcctoThrghSttnList?_type=json&cityCode=23&routeId={r}&numOfRows=300&pageNo=1&'+k))
except Exception as e: print('OUT tago parse',repr(e))
G='https://apis.data.go.kr/6410000/'
show('gg base',get(G+'baseinfoservice/v2/getBaseInfoItemv2?format=json&'+k),2500)
show('gg route',get(G+'busrouteservice/v2/getBusRouteListv2?format=json&keyword=720&'+k))
show('gg area',get(G+'busrouteservice/v2/getAreaBusRouteListv2?format=json&keyword=1&areaId=01&'+k))
d=datetime.datetime.utcnow()+datetime.timedelta(hours=9)
for day in (0,1):
    s=(d-datetime.timedelta(days=day)).strftime('%Y%m%d')
    for f in('route','routestation','station'):
        for h in('http','https'): show(f'gbis {h} {f}{s}',get(f'{h}://openapi.gbis.go.kr/ws/download?{f}{s}.txt'),500)
for i in ('15124068','15123950'):
    show('golink '+i,get(f'https://www.data.go.kr/tcs/dss/selectFileDataGoLink.do?publicDataPk={i}'),600)
    h=get(f'https://www.data.go.kr/data/{i}/fileData.do').decode('utf8','replace')
    for m in re.finditer(r'function fn_fileDataGoLink',h): print('OUT js',h[m.start():m.start()+900].replace('\n',' '))
    print('OUT urls',i,sorted(set(re.findall(r'https?://[^\s"\'<>]*(?:gg\.go|gbis|gyeonggi)[^\s"\'<>]*',h)))[:10])
