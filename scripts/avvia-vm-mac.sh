#!/bin/zsh
# Avvia la macchina virtuale SolidOS sul Mac con tutte le periferiche: casse e microfono
# (HDA, entrata e uscita accese), USB 3 e la fotocamera del Mac collegata appena parte
# (VirtualBox non ricorda la fotocamera da un avvio all'altro: va ricollegata ogni volta).
#
# Uso: scripts/avvia-vm-mac.sh [nome-macchina]      (predefinita: SolidOS)
# La prima volta macOS chiede il permesso per microfono e fotocamera a VirtualBox: va concesso
# (Impostazioni di Sistema › Privacy e sicurezza › Microfono / Videocamera).

VM=${1:-SolidOS}
stato=$(VBoxManage showvminfo "$VM" --machinereadable | sed -n 's/^VMState="\(.*\)"/\1/p')

if [[ $stato != running ]]; then
    # impostazioni che si cambiano solo a macchina spenta
    VBoxManage modifyvm "$VM" --audio-enabled on --audio-controller hda --audio-in on --audio-out on --usb-xhci on
    VBoxManage startvm "$VM" --type gui || exit 1
    for _ in {1..30}; do
        VBoxManage showvminfo "$VM" --machinereadable | grep -q '^VMState="running"' && break
        sleep 1
    done
    sleep 3
fi

# la fotocamera del Mac (non quella dell'iPhone, che compare solo quando è vicino)
cam=$(VBoxManage list webcams | grep -m1 -E '^\.[0-9]+ ".*(MacBook|FaceTime|Fotocamera di Mac)' | cut -d' ' -f1)
[[ -z $cam ]] && cam=.1
if VBoxManage controlvm "$VM" webcam list | grep -q .; then
    echo "Fotocamera già collegata"
elif VBoxManage controlvm "$VM" webcam attach "$cam"; then
    echo "Fotocamera collegata ($cam)"
fi
