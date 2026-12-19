<?php
error_reporting(E_ALL & ~E_NOTICE & ~E_WARNING & ~E_DEPRECATED);
require '/var/www/endpoints/lib/config.php';
require '/var/www/endpoints/lib/utils.php';
require '/var/www/endpoints/lib/vboxconnector.php';
$_SESSION = ['valid' => true, 'admin' => true, 'user' => 'admin'];
$vbox = new vboxconnector();
$vbox->skipSessionCheck = true;
try {
    $vbox->connect();
    $count = 0;
    foreach ($vbox->vbox->machines as $machine) {
        if (!$machine->accessible) continue;
        $result = $vbox->remote_machineGetDetails(['vm' => $machine->id]);
        if (!isset($result['id'], $result['CPUCount'])) throw new RuntimeException('Missing VM details');
        echo 'VM details OK: architecture=' . ($result['platformArchitecture'] ?? 'unknown') . "\n";
        $count++;
        $machine->releaseRemote();
    }
    if ($count === 0) throw new RuntimeException('No accessible VMs to verify');
    echo 'Verified VM count: ' . $count . "\n";
} catch (Throwable $e) {
    fwrite(STDERR, $e->getMessage() . "\n");
    exit(1);
}
