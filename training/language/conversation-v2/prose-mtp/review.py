from summary import *
good={1057,1061,1,17,47,77,119,123,128,158,185,190,203,211,246,263,273,297,308,323,329,337,339,350,352,367,370,375,383,398,402,432,446,472,516,532,547,572,576,578,590,626,665,681,696,740,787,817,832,858,890,893,896,898,922,938,945,946,959,980,982,984,987,1022,1087,1120,1123,1130,1142,1144,1146,1152,1167,1177,1184,1212,1237,1285,1337,1341,1345,1370,1390,1417}
tags={}
for i,(uid,(topic,panel,text,stop)) in enumerate(read(root/'BLIND.json').items()):
    if panel=='caption':
        tags[uid]='c' if i in good else 'u'
    elif panel=='sample':
        tags[uid]='screened'
    else:
        tags[uid]='u' if i in (891,913,998,1186) else 'ur'
save('REVIEW.json',tags)
