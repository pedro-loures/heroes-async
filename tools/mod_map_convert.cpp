#include "StdInc.h"
#include "Global.h"
#include "lib/GameLibrary.h"
#include "lib/VCMIDirs.h"
#include "lib/logging/CBasicLogConfigurator.h"
#include "lib/filesystem/Filesystem.h"
#include "lib/mapping/CMapService.h"
#include "lib/mapping/CMap.h"
#include "lib/callback/EditorCallback.h"

// Local test utility: convert a supplied map into VCMI's native format.
int main(int argc,char ** argv)
{
    if(!std::getenv("HEROES_PROFILE") || argc!=3)return 2;
    CBasicLogConfigurator logger(VCMIDirs::get().userLogsPath()/"map-convert.log",nullptr);
    logger.configureDefault();
    LIBRARY=new GameLibrary;
    LIBRARY->initializeFilesystem(false);
    LIBRARY->initializeLibrary();
    try{
        CMapService service;
        EditorCallback callback(nullptr);
        auto map=service.loadMap(ResourcePath(std::string("Maps/")+argv[1],EResType::MAP),&callback);
        service.saveMap(map,boost::filesystem::path(argv[2]));
    }catch(const std::exception & e){std::cerr << e.what() << std::endl;return 3;}
    delete LIBRARY;
    LIBRARY=nullptr;
    return 0;
}
