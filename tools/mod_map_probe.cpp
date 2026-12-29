#include "StdInc.h"
#include "Global.h"
#include "lib/GameLibrary.h"
#include "lib/VCMIDirs.h"
#include "lib/logging/CBasicLogConfigurator.h"
#include "lib/filesystem/Filesystem.h"
#include "lib/mapping/CMapService.h"
#include "lib/mapping/CMapHeader.h"
#include "lib/mapping/CMap.h"
#include "lib/callback/EditorCallback.h"
#include "lib/modding/CModHandler.h"
#include "lib/modding/IdentifierStorage.h"
#include "lib/entities/hero/CHeroHandler.h"
#include "lib/entities/hero/CHeroClass.h"
#include <boost/filesystem/fstream.hpp>

// Local diagnostic only. This does not authorize a map or create match rules.
int main(int argc, char ** argv)
{
    if(!std::getenv("HEROES_PROFILE") || argc != 2) return 2;
    CBasicLogConfigurator logger(VCMIDirs::get().userLogsPath()/"map-header-probe.log",nullptr);
    logger.configureDefault();
    LIBRARY=new GameLibrary;
    LIBRARY->initializeFilesystem(false);
    LIBRARY->initializeLibrary();
    if(!LIBRARY->identifiersHandler->getModsWithFailedRequests().empty())return 3;
    try {
        if(std::string(argv[1])=="--export-maps"){
            auto * resources=CResourceHandler::get();
            resources->updateFilteredFiles([](const std::string & mount){return boost::algorithm::starts_with(mount,"MAPS/");});
            auto found=resources->getFilteredFiles([](const ResourcePath & id){return id.getType()==EResType::MAP && boost::algorithm::starts_with(id.getName(),"MAPS/");});
            found.erase(ResourcePath("Maps/Tutorial.tut",EResType::MAP));
            found.erase(ResourcePath("Maps/BattleOnlyMode.vmap",EResType::MAP));
            std::set<ResourcePath> sorted(found.begin(),found.end());
            auto destination=VCMIDirs::get().userDataPath()/"ha-map-export";
            if(!boost::filesystem::create_directory(destination))return 6;
            size_t index=0;
            for(const auto & id:sorted){
                auto input=resources->load(id);
                std::array<ui8,65536> buffer;
                auto size=input->getSize();
                auto first=input->read(buffer.data(),std::min<si64>(buffer.size(),size));
                if(first<=0)return 7;
                bool zipped=first>=4 && buffer[0]=='P' && buffer[1]=='K' && buffer[2]==3 && buffer[3]==4;
                auto output=destination/(std::to_string(index++)+(zipped ? ".vmap" : ".h3m"));
                boost::filesystem::ofstream out(output,std::ios::binary);
                if(!out)return 8;
                out.write(reinterpret_cast<const char *>(buffer.data()),first);
                si64 copied=first;
                while(copied<size){
                    auto count=input->read(buffer.data(),std::min<si64>(buffer.size(),size-copied));
                    if(count<=0)return 9;
                    out.write(reinterpret_cast<const char *>(buffer.data()),count);
                    if(!out)return 10;
                    copied+=count;
                }
                out.close();
                if(!out || copied!=size){std::cerr << "HA_EXPORT_ERROR " << copied << " " << size << " " << bool(out) << std::endl;return 11;}
            }
            std::cout << "HA_EXPORT_OK " << index << std::endl;
            delete LIBRARY;
            LIBRARY=nullptr;
            return 0;
        }
        CMapService loader;
        auto map=loader.loadMapHeader(ResourcePath(std::string("Maps/")+argv[1],EResType::MAP));
        auto missing=CMapService::verifyMapHeaderMods(*map);
        EditorCallback callback(nullptr);
        auto full=loader.loadMap(ResourcePath(std::string("Maps/")+argv[1],EResType::MAP),&callback);
        if(!full || full->width!=map->width || full->height!=map->height ||
           !LIBRARY->identifiersHandler->getModsWithFailedRequests().empty())return 5;
        std::cout << "HA_LOAD_OK" << std::endl;
        std::cout << "HA_HEADER " << map->width << " " << map->height << " " << missing.size() << std::endl;
        for(size_t seat=0;seat<map->players.size();++seat){
            const auto & player=map->players[seat];
            if(!player.canAnyonePlay())continue;
            std::cout << "HA_PLAYER " << seat << " " << player.canHumanPlay << " " << player.canComputerPlay << " " << player.team.getNum() << " " << player.defaultHero().getNum() << " " << player.defaultCastle().getNum() << " " << player.isFactionRandom << " " << player.mainCustomHeroId.getNum() << " " << (player.defaultHero()!=HeroTypeID::NONE || !player.heroesNames.empty()) << " FACTIONS";
            for(auto faction:player.allowedFactions)std::cout << " " << faction.getNum();
            std::cout << std::endl;
        }
        for(const auto & disposed:map->disposedHeroes){
            unsigned int mask=0;
            for(const auto & color:disposed.players)mask |= 1u << color.getNum();
            std::cout << "HA_DISPOSED " << disposed.heroId.getNum() << " " << mask << std::endl;
        }
        for(auto id:map->allowedHeroes){
            const auto * hero=(*LIBRARY->heroh)[id];
            if(hero && hero->heroClass)std::cout << "HA_HERO " << id.getNum() << " " << hero->heroClass->faction.getNum() << std::endl;
        }
    } catch(const std::exception & e){std::cerr << "HA_ERROR " << e.what() << std::endl;return 4;}
    delete LIBRARY;
    LIBRARY=nullptr;
    return 0;
}
