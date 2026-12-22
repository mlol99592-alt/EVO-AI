"""Session-only chats are separate from persisted history and long-term memory."""
from __future__ import annotations
from backend.preferences import MemoryPreferences
import json

class ChatSessions:
    def __init__(self,store):self.store=store;self.items={};self.temporary={};self._next=-1;self._message=-1
    def create(self,title='New conversation',project='',kind='chat',character_id=None):
        if MemoryPreferences.read(self.store).save_history:
            cid=self.store.create_conversation(title)
            with self.store.connect() as db:db.execute('UPDATE conversations SET project=?,kind=?,character_id=? WHERE id=?',(project,kind,character_id,cid))
        else:
            cid=self._next;self._next-=1;self.temporary[cid]=dict(id=cid,title=title,project=project,kind=kind,character_id=character_id,system_prompt='')
        self.items[cid]=[];return cid
    def messages(self,cid):
        if cid not in self.items:self.items[cid]=self.store.message_page(cid,limit=100)
        for row in self.items[cid]:
            if 'images_json' in row and 'attachments' not in row:row['attachments']=json.loads(row['images_json'])
        return self.items[cid]
    def append(self,cid,role,content,attachments=None):
        current=self.messages(cid)
        persisted=cid>0 and MemoryPreferences.read(self.store).save_history
        if persisted:
            self.store.add_message(cid,role,content);row=self.store.message_page(cid,limit=1)[0]
            if attachments:
                with self.store.connect() as db:db.execute('UPDATE messages SET images_json=? WHERE id=?',(json.dumps(attachments),row['id']))
        else:
            row={'id':self._message,'conversation_id':cid,'role':role,'content':content};self._message-=1
        row['attachments']=attachments or [];current.append(row);return row
    def edit(self,cid,message_id,text):
        if message_id>0:self.store.update_message(message_id,text)
        for message in self.messages(cid):
            if message['id']==message_id:
                message['content']=text;return
    def delete(self,cid,message_id):
        if message_id>0:self.store.delete_message(message_id)
        self.items[cid]=[m for m in self.messages(cid) if m['id']!=message_id]
    def rows(self,kind='chat',character_id=None,query=''):
        rows=self.store.search_conversations(query,kind,character_id)
        rows += [r for r in self.temporary.values() if r['kind']==kind and (character_id is None or r['character_id']==character_id) and query.casefold() in r['title'].casefold()]
        return rows
