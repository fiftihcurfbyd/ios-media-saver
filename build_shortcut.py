import json,plistlib,uuid,sys
from pathlib import Path
ROOT=Path(__file__).parent
OUT=ROOT/'dist';OUT.mkdir(exist_ok=True)
actions=[]
def add(name,**params):
    params['UUID']=str(uuid.uuid4()).upper()
    actions.append({'WFWorkflowActionIdentifier':'is.workflow.actions.'+name,'WFWorkflowActionParameters':params})
    return ref(params['UUID'],params.get('CustomOutputName',name))
def ref(uid,name):
    return {'WFSerializationType':'WFTextTokenAttachment','Value':{'Type':'ActionOutput','OutputUUID':uid,'OutputName':name}}
def token(prefix='',value=None,suffix=''):
    if value is None:return {'WFSerializationType':'WFTextTokenString','Value':{'string':prefix}}
    n=len(prefix.encode('utf-16-le'))//2
    return {'WFSerializationType':'WFTextTokenString','Value':{'string':prefix+'\ufffc'+suffix,'attachmentsByRange':{'{%d, 1}'%n:value['Value']}}}
def dictionary(items):
    return {'WFSerializationType':'WFDictionaryFieldValue','Value':{'WFDictionaryFieldValueItems':[{'WFItemType':0,'WFKey':token(k),'WFValue':token(value=v) if isinstance(v,dict) else token(v)} for k,v in items.items()]}}

key=add('gettext',WFTextActionText='请粘贴安装页的专属配置码',CustomOutputName='配置码')
add('comment',WFCommentActionText='复制抖音或小红书完整分享口令，再运行本指令。视频和全部图片逐项保存到相册。仅请求你自己的服务器。首次运行允许剪贴板、网络与照片权限。')
clip=add('getclipboard',CustomOutputName='分享口令')
cliptext=add('detect.text',WFInput=clip,CustomOutputName='口令文本')
result_raw=add('downloadurl',WFURL='http://8.148.80.98/media-saver/parse',WFHTTPMethod='POST',WFHTTPBodyType='JSON',WFJSONValues=dictionary({'text':cliptext}),WFHTTPHeaders=dictionary({'X-API-Key':key}),CustomOutputName='服务器响应')
result=add('detect.dictionary',WFInput=result_raw,CustomOutputName='解析结果')
error=add('getvalueforkey',WFInput=result,WFDictionaryKey='error',WFGetDictionaryValueType='Value',CustomOutputName='错误原因')
error_length=add('count',Input=error,WFCountType='Characters',CustomOutputName='错误文字长度')
group=str(uuid.uuid4()).upper()
add('conditional',WFInput={'Type':'Variable','Variable':error_length},WFCondition=2,WFNumberValue=0,WFControlFlowMode=0,GroupingIdentifier=group)
add('alert',WFAlertActionTitle='暂时无法保存',WFAlertActionMessage=token(value=error),WFAlertActionCancelButtonShown=False)
add('exit')
add('conditional',WFControlFlowMode=2,GroupingIdentifier=group)
items=add('getvalueforkey',WFInput=result,WFDictionaryKey='items',WFGetDictionaryValueType='Value',CustomOutputName='媒体列表')
repeat=str(uuid.uuid4()).upper()
add('repeat.each',WFInput=items,WFControlFlowMode=0,GroupingIdentifier=repeat)
repeat_item={'WFSerializationType':'WFTextTokenAttachment','Value':{'Type':'Variable','VariableName':'Repeat Item'}}
media=add('downloadurl',WFURL=token(value=repeat_item),WFHTTPMethod='GET',CustomOutputName='媒体文件')
add('savetocameraroll',WFInput=media)
add('repeat.each',WFControlFlowMode=2,GroupingIdentifier=repeat)
count=add('getvalueforkey',WFInput=result,WFDictionaryKey='count',WFGetDictionaryValueType='Value',CustomOutputName='保存数量')
add('notification',WFNotificationActionTitle='已保存到相册',WFNotificationActionBody=token('已保存 ',count,' 项视频或图片。'))

shortcut={
 'WFWorkflowName':'抖音小红书存相册 v5',
 'WFWorkflowClientVersion':'3107.0.8.2','WFWorkflowClientRelease':'22.1',
 'WFWorkflowMinimumClientVersion':900,'WFWorkflowMinimumClientVersionString':'900',
 'WFWorkflowTypes':['NCWidget'],'WFWorkflowHasShortcutInputVariables':False,
 'WFWorkflowInputContentItemClasses':['WFStringContentItem','WFURLContentItem'],
 'WFWorkflowIcon':{'WFWorkflowIconStartColor':4282601983,'WFWorkflowIconGlyphNumber':61443},
 'WFWorkflowImportQuestions':[{'ParameterKey':'WFTextActionText','Category':'Parameter','ActionIndex':0,'Text':'粘贴安装页复制的专属配置码。只配置一次，以后复制口令即可保存。','DefaultValue':''}],
 'WFWorkflowActions':actions,
}
(OUT/'抖音小红书存相册-源码.plist').write_bytes(plistlib.dumps(shortcut,fmt=plistlib.FMT_XML))
(ROOT/'media-saver.unsigned.shortcut').write_bytes(plistlib.dumps(shortcut,fmt=plistlib.FMT_BINARY))
print('Generated',len(actions),'actions; no credentials embedded')
if '--sign' in sys.argv:
    sys.path.insert(0,str(ROOT/'shortcut-signer'))
    import sign
    from curl_cffi import requests
    response=requests.post(sign.HUBSIGN_URL,json={'shortcutName':'抖音小红书存相册 v5','shortcut':plistlib.dumps(shortcut).decode()},headers=sign.HEADERS,impersonate='chrome',timeout=35)
    response.raise_for_status()
    data=response.content
    assert data[:4]==b'AEA1'
    (OUT/'抖音小红书存相册.shortcut').write_bytes(data)
    print('Signed shortcut:',len(data),'bytes, AEA1:',data[:4]==b'AEA1')
