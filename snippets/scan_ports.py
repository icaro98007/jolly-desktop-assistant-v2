import socket

def scan_ports(host, port_range):
    open_ports = []
    for port in range(*port_range):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(0.5)
        result = sock.connect_ex((host, port))
        if result == 0:
            open_ports.append(port)
        sock.close()
    return open_ports

if __name__ == "__main__":
    host = input("Ingresa la dirección IP o el nombre del host: ")
    port_range = (1, 1024)  # Escanea los primeros 1024 puertos
    open_ports = scan_ports(host, port_range)
    print(f"Puertos abiertos en {host}: {open_ports}")