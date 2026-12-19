"""Inventory definitions in this APK's DEX and match its native declarations.

The input uses DEX 035 and simple JNI names with no overloaded native methods.
This is a count of declarations, independent of whether gameplay calls them.
"""
import struct


def inventory(data, exports):
    if data[:8]!=b'dex\n035\0' or len(data)!=struct.unpack_from('<I',data,32)[0]:
        raise ValueError('Unexpected DEX format or length')
    _,strings,_,types,_,_,_,_,_,methods,count,classes=struct.unpack_from('<12I',data,56)

    def word(offset):
        return struct.unpack_from('<I',data,offset)[0]

    def uleb(offset):
        value=0
        for k in range(5):
            b=data[offset+k]
            value|=(b&127)<<(7*k)
            if b<128:return value,offset+k+1
        raise ValueError('Invalid DEX integer')

    def string(index):
        _,start=uleb(word(strings+4*index))
        return data[start:data.index(b'\0',start)].decode('ascii')

    native={}
    defined=with_code=0
    for i in range(count):
        offset=classes+32*i
        p=word(offset+24)
        if not p:continue
        static,p=uleb(p)
        instance,p=uleb(p)
        direct,p=uleb(p)
        virtual,p=uleb(p)
        for _ in range(2*(static+instance)):
            _,p=uleb(p)
        # Method indices are delta-coded separately for each list.
        for total in (direct,virtual):
            index=0
            for _ in range(total):
                delta,p=uleb(p)
                index+=delta
                flags,p=uleb(p)
                code,p=uleb(p)
                defined+=1
                with_code+=bool(code)
                if not flags&0x100:continue
                owner=string(word(types+4*word(offset)))[1:-1]
                name=string(word(methods+8*index+4))
                key='Java_'+owner.replace('/','_')+'_'+name
                if key in native:raise ValueError('Unexpected overloaded JNI method')
                native[key]=exports.get(key)
    return {'classes':count,'defined_methods':defined,'methods_with_code':with_code,
            'native_declarations':len(native),'matching_exports':sum(bool(x) for x in native.values()),
            'without_named_export':sorted(key for key,value in native.items() if not value)}
