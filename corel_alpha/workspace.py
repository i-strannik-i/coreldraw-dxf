"""Register an independent WPF docker in a closed Corel user workspace."""
import html
import io
import re
import zipfile
import xml.etree.ElementTree as ET

DOCKER='95f80a47-71c3-4866-9f1b-6f30331db222'
HOST='213ffabe-eda4-4b59-a63c-58b2318f9b68'
BAR='da058455-806b-4263-b48b-cd384893081e'
TOGGLE=DOCKER+'_ToggleButton'
STANDARD='c2b44f69-6dec-444e-a37e-5dbf7ff43dae'


def merge_workspace(data, assembly):
    with zipfile.ZipFile(io.BytesIO(data)) as source:
        xml=source.read('content/workspace.xml').decode('utf-8')
        root=ET.fromstring(xml)
        # The native beta replaces our former VBA toolbar; unrelated UI stays.
        legacy_bar='a6c07fb3-ef6e-44af-89b8-efab393015ce'
        legacy={n.get('guid') for n in root.findall('items/itemData') if n.get('dynamicCommand','').startswith('SkladCorelDXF.')}
        legacy.update('87260fe1-e755-4c95-9f68-2aa2f3dc500'+str(i) for i in range(1,5))
        for guid in legacy-{None}:
            xml=re.sub(r'<itemData\b(?=[^>]*\bguid="'+re.escape(guid)+r'")[^>]*?(?:/>|>.*?</itemData>)','',xml,flags=re.S)
            xml=re.sub(r'<item\b(?=[^>]*\bguidRef="'+re.escape(guid)+r'")[^>]*?(?:/>|>.*?</item>)','',xml,flags=re.S)
            xml=xml.replace('itemRef="'+guid+'"','itemRef="'+TOGGLE+'"')
        xml=re.sub(r'<commandBarData\b(?=[^>]*\bguid="'+legacy_bar+r'")[^>]*?(?:/>|>.*?</commandBarData>)','',xml,flags=re.S)
        xml=re.sub(r'<toolbar\b(?=[^>]*\bguidRef="'+legacy_bar+r'")[^>]*?(?:/>|>.*?</toolbar>)','',xml,flags=re.S)
        if root.tag!='uiConfig' or root.find('commandBars') is None:raise ValueError('Unsupported Corel workspace')
        def section(name):
            nonlocal xml
            if root.find(name) is None:xml=xml.replace('</uiConfig>','<'+name+'></'+name+'></uiConfig>',1)
            else:xml=re.sub('<'+name+r'\s*/>','<'+name+'></'+name+'>',xml,count=1)
        section('items');section('dockers')
        # A prior AddDocker may have generated another host ID for our docker.
        old=root.find('dockers/dockerData[@guid="'+DOCKER+'"]')
        owned={HOST,TOGGLE}
        if old is not None:owned.update(n.get('guidRef') for n in old.findall('.//item'))
        for guid in owned-{None}:
            xml=re.sub(r'<itemData\b(?=[^>]*\bguid="'+re.escape(guid)+r'")[^>]*?(?:/>|>.*?</itemData>)','',xml,flags=re.S)
        xml=re.sub(r'<dockerData\b(?=[^>]*\bguid="'+DOCKER+r'")[^>]*?(?:/>|>.*?</dockerData>)','',xml,flags=re.S)
        hosted=html.escape(str(assembly)+',CorelDXFAlpha.AlphaPanel',quote=True)
        items=(f'<itemData guid="{HOST}" type="wpfhost" hostedType="{hosted}"/>'
               f'<itemData guid="{TOGGLE}" type="checkButton" userCaption="CorelDXF" noBmpOnMenu="true" check="*Docker(\'{DOCKER}\')"/>')
        xml=xml.replace('</items>',items+'</items>',1)
        definition=(f'<dockerData guid="{DOCKER}" userCaption="CorelDXF Beta" dock="fill">'
                    f'<container><item dock="fill" guidRef="{HOST}"/></container></dockerData>')
        xml=xml.replace('</dockers>',definition+'</dockers>',1)
        xml=re.sub(r'<commandBarData\b(?=[^>]*\bguid="'+BAR+r'")[^>]*?(?:/>|>.*?</commandBarData>)','',xml,flags=re.S)
        bar=(f'<commandBarData guid="{BAR}" type="toolbar" nonLocalizableName="CorelDXF Beta" userCaption="CorelDXF Beta" userCreated="true">'
             f'<toolbar type="toolbar" dock="fill" itemFace="textRightOfImage"><item guidRef="{TOGGLE}"/></toolbar></commandBarData>')
        xml=xml.replace('</commandBars>',bar+'</commandBars>',1)
        if root.find('.//toolbar[@guidRef="'+BAR+'"]') is None:
            anchor=r'(<toolbar\b(?=[^>]*\bguidRef="'+STANDARD+r'")[^>]*?(?:/>|>\s*</toolbar>))'
            xml,count=re.subn(anchor,lambda m:m[0]+f'<toolbar guidRef="{BAR}" dock="top" userVisibility="true"/>',xml,count=1)
            if not count:raise ValueError('Open and close Corel once to create its standard toolbar layout')
        if root.find('.//dockerData[@guidRef="'+DOCKER+'"]') is None:
            pattern=r'(<viewHost\b(?=[^>]*\bcategory="view\+docker")[^>]*>)(.*?)(</viewHost>)'
            def host(match):
                opening=re.sub(r'\sselectedView="[^"]*"','',match[1])[:-1]+' selectedView="'+DOCKER+'">'
                return opening+match[2]+f'<dockerData guidRef="{DOCKER}" category="view+docker"/>'+match[3]
            xml,count=re.subn(pattern,host,xml,count=1,flags=re.S)
            if not count:raise ValueError('Open a standard Corel docker and close Corel, then retry installation')
        ET.fromstring(xml)
        output=io.BytesIO()
        with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as target:
            for entry in source.infolist():
                target.writestr(entry,xml.encode('utf-8') if entry.filename=='content/workspace.xml' else source.read(entry.filename))
        return output.getvalue()
