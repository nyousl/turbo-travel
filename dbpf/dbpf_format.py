
class Bitfield:
    def __init__(self, bits, bitslices):

        self.bitfield = str(bin(bits)).replace("0b", "").replace("'", "").replace(" ", "").zfill(32)
       # print("Bit field ", self.bitfield)

       # print("BF, ", self.bitfield, " ", type(self.bitfield))

        #print(self.bitfield)
        self.bitslices = bitslices[::-1]
        #print(self.bitslices)

    def get_bit_values(self):
        self.datas = []
        element_count = 0
        byte_list = []
        #print(datas)
        currentBytesRead = 0
       # print(self.bitfield)
        for bits in  self.bitslices:
            element = self.bitfield[currentBytesRead:currentBytesRead+bits]
            currentBytesRead += bits
            #print(element)
            self.datas.append(element)

            element_count += 1

        binary_data = "".join(self.datas)
       # print(binary_data)
        new_data = []
        bitsRead = 0
        for bitslice in self.bitslices:
            new_data.append(int(binary_data[bitsRead:bitsRead+bitslice], base=2))
            bitsRead += bitslice
        new_data.reverse()
       # print(new_data)

        return new_data


def sum(numbers):
    total = 0
    for x in numbers:
        total += x
    return total

class BitfieldWriter:
    """Empacota valores em um campo de bits (primeiro valor = bits mais baixos).

    Versao em Python puro (a antiga usava o pacote `bitarray`). Mesmo resultado:
    BitfieldWriter([512, 1], [31, 1]) -> 0b1000...01000000000 = 2147484160.
    """

    def __init__(self, datas, bitslices):
        self.bitslices = [int(b) for b in bitslices]
        self.value = 0
        shift = 0
        for data, bits in zip(datas, self.bitslices):
            self.value |= (int(data) & ((1 << bits) - 1)) << shift
            shift += bits
        self.total_bits = shift
        self.datas = format(self.value, "0{}b".format(self.total_bits))

    def set_bit_values(self):
        # Texto binario (MSB primeiro); o chamador faz int(texto, base=2).
        return self.datas
